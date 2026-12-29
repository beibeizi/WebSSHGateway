from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

import asyncssh

from app.core.logging import get_logger
from app.models.connection import Connection

logger = get_logger(__name__)
Connector = Callable[[Connection, dict[str, Any]], Awaitable[asyncssh.SSHClientConnection]]
CacheKey = tuple[int, str]


@dataclass
class _ClientEntry:
    configuration: tuple[int, str, int, str, str, str]
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    client: asyncssh.SSHClientConnection | None = None
    connecting: asyncio.Task[None] | None = None
    idle_timer: asyncio.TimerHandle | None = None
    invalidated: bool = False


class AuxiliarySSHClientPool:
    """为每个用户的会话复用独立的监控 SSH 连接。"""

    def __init__(self, connector: Connector, idle_timeout: float = 60.0) -> None:
        self._connector = connector
        self._idle_timeout = idle_timeout
        self._entries: dict[CacheKey, _ClientEntry] = {}
        self._closing_tasks: set[asyncio.Task[None]] = set()
        self._closed = False

    async def _wait_closed(self, client: asyncssh.SSHClientConnection) -> None:
        try:
            await asyncio.wait_for(client.wait_closed(), timeout=5.0)
        except TimeoutError:
            client.abort()
            logger.warning("等待监控 SSH 连接关闭超时")
        except Exception:
            logger.exception("等待监控 SSH 连接关闭时发生异常")

    def _close_client(self, entry: _ClientEntry) -> asyncio.Task[None] | None:
        client, entry.client = entry.client, None
        if client is None:
            return None
        client.close()
        task = asyncio.create_task(self._wait_closed(client))
        self._closing_tasks.add(task)
        task.add_done_callback(self._closing_tasks.discard)
        return task

    def _discard(self, key: CacheKey, entry: _ClientEntry) -> list[asyncio.Task[None]]:
        if self._entries.get(key) is entry:
            self._entries.pop(key)
        entry.invalidated = True
        if entry.idle_timer is not None:
            entry.idle_timer.cancel()
            entry.idle_timer = None
        tasks = []
        if entry.connecting is not None and not entry.connecting.done():
            entry.connecting.cancel()
            tasks.append(entry.connecting)
        if closing := self._close_client(entry):
            tasks.append(closing)
        return tasks

    async def _connect(self, entry: _ClientEntry, connection: Connection, auth_payload: dict[str, Any]) -> None:
        entry.client = await self._connector(connection, auth_payload)

    @asynccontextmanager
    async def acquire(
        self,
        session_id: str,
        connection: Connection,
        auth_payload: dict[str, Any],
    ) -> AsyncIterator[asyncssh.SSHClientConnection]:
        if self._closed:
            raise asyncssh.ConnectionLost("监控 SSH 连接池已关闭")

        key = (connection.user_id, session_id)
        # 加密数据用于识别凭据变化，缓存中不保存明文。
        configuration = (
            connection.id, connection.host, connection.port, connection.username,
            connection.auth_type, connection.auth_data,
        )
        entry = self._entries.get(key)
        if entry is not None and entry.configuration != configuration:
            self._discard(key, entry)
            entry = None
        if entry is None:
            entry = self._entries[key] = _ClientEntry(configuration)

        # 同一会话的监控请求串行使用连接，以限制设备上的并发命令通道数。
        async with entry.lock:
            if entry.invalidated:
                raise asyncssh.ConnectionLost("监控 SSH 连接已释放")
            if entry.idle_timer is not None:
                entry.idle_timer.cancel()
                entry.idle_timer = None

            try:
                if entry.client is not None and entry.client.is_closed():
                    self._close_client(entry)
                if entry.client is None:
                    entry.connecting = asyncio.create_task(self._connect(entry, connection, auth_payload))
                    try:
                        await entry.connecting
                    except asyncio.CancelledError:
                        if entry.invalidated and not asyncio.current_task().cancelling():
                            raise asyncssh.ConnectionLost("监控 SSH 连接已释放") from None
                        raise
                    finally:
                        entry.connecting = None
                if entry.invalidated:
                    raise asyncssh.ConnectionLost("监控 SSH 连接已释放")
                assert entry.client is not None
                yield entry.client
            except (asyncio.CancelledError, asyncssh.DisconnectError):
                self._close_client(entry)
                raise
            finally:
                # 任务取消或关闭后也检查延迟完成的连接，避免留下未被引用的客户端。
                if entry.invalidated:
                    self._close_client(entry)
                else:
                    entry.idle_timer = asyncio.get_running_loop().call_later(
                        self._idle_timeout, self._discard, key, entry,
                    )

    def discard_session(self, session_id: str) -> list[asyncio.Task[None]]:
        return [
            task
            for key, entry in list(self._entries.items())
            if key[1] == session_id
            for task in self._discard(key, entry)
        ]

    async def close_session(self, session_id: str) -> None:
        tasks = self.discard_session(session_id)
        if tasks:
            await asyncio.shield(asyncio.gather(*tasks, return_exceptions=True))

    async def close(self) -> None:
        self._closed = True
        tasks = [task for key, entry in list(self._entries.items()) for task in self._discard(key, entry)]
        tasks.extend(self._closing_tasks.difference(tasks))
        if tasks:
            await asyncio.shield(asyncio.gather(*tasks, return_exceptions=True))
