from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import asyncssh
import pytest

from app.models.connection import Connection
from app.services.auxiliary_ssh import AuxiliarySSHClientPool


@dataclass
class FakeClient:
    closed: bool = False
    shutdown: asyncio.Event = field(default_factory=asyncio.Event)

    def is_closed(self) -> bool:
        return self.closed

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        self.shutdown.set()


def make_connection(user_id: int = 1, auth_data: str = "encrypted-1") -> Connection:
    return Connection(
        id=4, user_id=user_id, host="192.0.2.10", port=22,
        username="test", auth_type="password", auth_data=auth_data,
    )


@pytest.fixture
def make_pool():
    clients: list[FakeClient] = []

    async def connect(connection, auth_payload):
        await asyncio.sleep(0)
        client = FakeClient()
        clients.append(client)
        return client

    return lambda idle_timeout=60: (AuxiliarySSHClientPool(connect, idle_timeout), clients)


def test_serializes_concurrent_collectors_and_reuses_one_connection(make_pool) -> None:
    async def scenario() -> None:
        pool, clients = make_pool()
        connection = make_connection()
        active = 0

        async def collect():
            nonlocal active
            async with pool.acquire("session", connection, {}) as client:
                active += 1
                assert active == 1
                await asyncio.sleep(0)
                active -= 1
                return client

        results = await asyncio.gather(*(collect() for _ in range(10)))
        assert len(clients) == 1
        assert all(result is clients[0] for result in results)
        assert not clients[0].is_closed()
        await pool.close()
        assert clients[0].shutdown.is_set()

    asyncio.run(scenario())


def test_isolates_users_and_sessions_and_replaces_changed_credentials(make_pool) -> None:
    async def scenario() -> None:
        pool, _ = make_pool()
        connection = make_connection()
        async with pool.acquire("session", connection, {}) as original:
            pass
        async with pool.acquire("other-session", connection, {}) as other_session:
            assert other_session is not original
        async with pool.acquire("session", make_connection(user_id=2), {}) as other_user:
            assert other_user is not original
        async with pool.acquire("session", make_connection(auth_data="encrypted-2"), {}) as replacement:
            assert replacement is not original
            assert original.is_closed()
            assert not other_session.is_closed()
            assert not other_user.is_closed()
        await pool.close()

    asyncio.run(scenario())


def test_reconnects_on_remote_disconnect_and_never_replays_operation(make_pool) -> None:
    async def scenario() -> None:
        pool, clients = make_pool()
        connection = make_connection()

        with pytest.raises(asyncssh.ConnectionLost):
            async with pool.acquire("session", connection, {}) as first:
                raise asyncssh.ConnectionLost("连接中断")
        assert len(clients) == 1 and first.is_closed()

        async with pool.acquire("session", connection, {}) as second:
            assert second is not first
        second.close()
        async with pool.acquire("session", connection, {}) as third:
            assert third is not second
        assert len(clients) == 3
        await pool.close()

    asyncio.run(scenario())


def test_idle_timeout_starts_after_collection_and_closes_client(make_pool) -> None:
    async def scenario() -> None:
        pool, clients = make_pool(idle_timeout=0.01)
        connection = make_connection()
        async with pool.acquire("session", connection, {}) as first:
            await asyncio.sleep(0.025)
            assert not first.is_closed()
        await asyncio.wait_for(first.shutdown.wait(), timeout=1)
        async with pool.acquire("session", connection, {}) as second:
            assert second is not first
        assert len(clients) == 2
        await pool.close()

    asyncio.run(scenario())


def test_close_session_cancels_connection_and_rejects_queued_requests() -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def connect(connection, auth_payload):
            started.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        pool = AuxiliarySSHClientPool(connect)
        connection = make_connection()

        async def collect():
            async with pool.acquire("session", connection, {}):
                pytest.fail("已关闭的会话仍允许采集")

        active = asyncio.create_task(collect())
        await started.wait()
        queued = asyncio.create_task(collect())
        await asyncio.sleep(0)
        await pool.close_session("session")
        assert cancelled.is_set()
        for result in await asyncio.gather(active, queued, return_exceptions=True):
            assert isinstance(result, asyncssh.ConnectionLost)
        await pool.close()
        with pytest.raises(asyncssh.ConnectionLost):
            await collect()

    asyncio.run(scenario())


def test_cancelled_collection_closes_connection_and_next_request_recovers(make_pool) -> None:
    async def scenario() -> None:
        pool, clients = make_pool()
        connection = make_connection()
        started = asyncio.Event()

        async def collect():
            async with pool.acquire("session", connection, {}):
                started.set()
                await asyncio.Future()

        task = asyncio.create_task(collect())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert clients[0].is_closed()
        async with pool.acquire("session", connection, {}) as replacement:
            assert replacement is not clients[0]
        await pool.close()

    asyncio.run(scenario())
