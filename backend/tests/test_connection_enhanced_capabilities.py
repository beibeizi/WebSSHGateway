from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from app.api.connections import list_connections
from app.api.sessions import create_session, prepare_session, retry_enhanced_session
from app.core.db import Database
from app.models.connection import Connection
from app.models.session import SessionRecord
from app.models.user import User  # noqa: F401
from app.schemas.api import SessionCreateRequest
from app.services.bootstrap import ensure_connection_arch_columns
from app.services.connection_probe import reset_connection_probe, run_connection_probe
from app.services.crypto import CryptoService
from app.services.session_updates import SessionBroadcaster
from app.services.types import PtyInfo, RemoteCapabilities


class CapabilitySessionManager:
    def __init__(self, result: RemoteCapabilities) -> None:
        self.result = result
        self.calls = 0

    async def detect_remote_capabilities(self, connection, auth_payload):
        self.calls += 1
        return self.result

    def resolve_keepalive_binary(self, arch: str, remote_os: str):
        return Path("/tmp/keeplive.aarch64")


class LegacyPlatformSessionManager:
    def __init__(self) -> None:
        self.calls = 0

    async def detect_remote_platform(self, connection, auth_payload):
        self.calls += 1
        raise AssertionError("verified platform cache should be reused")

    def resolve_keepalive_binary(self, arch: str, remote_os: str):
        return Path("/tmp/keeplive.aarch64"), "/tmp/tmux.aarch64"


def seed_connection(database: Database, secret_key: bytes) -> int:
    crypto = CryptoService([secret_key])
    encrypted = crypto.encrypt(json.dumps({"password": "secret"}))
    auth_data = json.dumps({"nonce": encrypted.nonce, "ciphertext": encrypted.ciphertext})
    with database.session() as db:
        connection = Connection(
            user_id=1,
            name="OpenWrt",
            host="192.0.2.10",
            port=22,
            username="root",
            auth_type="password",
            auth_data=auth_data,
            remote_probe_status="verifying",
            remote_probe_version=1,
            enhanced_supported=False,
        )
        db.add(connection)
        db.flush()
        return connection.id


def test_connection_probe_persists_remote_enhanced_capability_error(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'app.db'}")
    database.create_tables()
    secret_key = b"12345678901234567890123456789012"
    connection_id = seed_connection(database, secret_key)
    manager = CapabilitySessionManager(
        RemoteCapabilities(
            "aarch64",
            "Linux",
            False,
            "目标机器临时目录禁止执行文件，无法启用增强持久化连接",
        )
    )
    config = SimpleNamespace(secret_keys=[secret_key])

    asyncio.run(
        run_connection_probe(
            database=database,
            config=config,
            session_manager=manager,
            connection_id=connection_id,
            user_id=1,
            probe_version=1,
        )
    )

    with database.session() as db:
        connection = db.execute(select(Connection).where(Connection.id == connection_id)).scalar_one()
        assert connection.remote_probe_status == "verified"
        assert connection.remote_arch == "aarch64"
        assert connection.remote_os == "Linux"
        assert connection.enhanced_supported is False
        assert connection.enhanced_probe_error == "目标机器临时目录禁止执行文件，无法启用增强持久化连接"
    assert manager.calls == 1


def test_prepare_session_reuses_cached_enhanced_capability_result(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'app.db'}")
    database.create_tables()
    secret_key = b"12345678901234567890123456789012"
    connection_id = seed_connection(database, secret_key)
    manager = CapabilitySessionManager(RemoteCapabilities("aarch64", "Linux", True, enhanced_remote_dir="/tmp/.webssh-gateway-0"))
    config = SimpleNamespace(secret_keys=[secret_key], keepalive_binary_dir="/tmp")
    state = SimpleNamespace(config=config, session_manager=manager)
    user = SimpleNamespace(id=1)

    with database.session() as db:
        connection = db.execute(select(Connection).where(Connection.id == connection_id)).scalar_one()
        connection.remote_probe_status = "verified"
        connection.remote_arch = "aarch64"
        connection.remote_os = "Linux"
        connection.enhanced_supported = False
        connection.enhanced_probe_error = "目标机器临时目录禁止执行文件，无法启用增强持久化连接"

    with database.session() as db:
        response = asyncio.run(prepare_session(connection_id, state=state, user=user, db=db))

    assert response.supports_enhanced is False
    assert response.should_prompt_enhance is False
    assert manager.calls == 0


def test_prepare_session_refreshes_legacy_platform_cache_without_capability_result(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'app.db'}")
    database.create_tables()
    secret_key = b"12345678901234567890123456789012"
    connection_id = seed_connection(database, secret_key)
    manager = CapabilitySessionManager(RemoteCapabilities("aarch64", "Linux", True, enhanced_remote_dir="/tmp/.webssh-gateway-0"))
    config = SimpleNamespace(secret_keys=[secret_key], keepalive_binary_dir="/tmp")
    state = SimpleNamespace(config=config, session_manager=manager)
    user = SimpleNamespace(id=1)

    with database.session() as db:
        connection = db.execute(select(Connection).where(Connection.id == connection_id)).scalar_one()
        connection.remote_probe_status = "verified"
        connection.remote_arch = "aarch64"
        connection.remote_os = "Linux"
        connection.enhanced_supported = False
        connection.enhanced_probe_error = None

    with database.session() as db:
        response = asyncio.run(prepare_session(connection_id, state=state, user=user, db=db))

    assert response.supports_enhanced is True
    assert response.should_prompt_enhance is True
    assert manager.calls == 1


def test_prepare_session_keeps_legacy_manager_compatible_with_verified_platform_cache(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'app.db'}")
    database.create_tables()
    secret_key = b"12345678901234567890123456789012"
    connection_id = seed_connection(database, secret_key)
    manager = LegacyPlatformSessionManager()
    config = SimpleNamespace(secret_keys=[secret_key], keepalive_binary_dir="/tmp")
    state = SimpleNamespace(config=config, session_manager=manager)
    user = SimpleNamespace(id=1)

    with database.session() as db:
        connection = db.execute(select(Connection).where(Connection.id == connection_id)).scalar_one()
        connection.remote_probe_status = "verified"
        connection.remote_arch = "aarch64"
        connection.remote_os = "Linux"
        connection.enhanced_supported = False
        connection.enhanced_probe_error = None

    with database.session() as db:
        response = asyncio.run(prepare_session(connection_id, state=state, user=user, db=db))

    assert response.supports_enhanced is True
    assert response.should_prompt_enhance is True
    assert manager.calls == 0


class RecordingSessionManager(CapabilitySessionManager):
    def __init__(self, result: RemoteCapabilities) -> None:
        super().__init__(result)
        self.paths: list[str | None] = []

    async def create_session(self, **kwargs):
        self.paths.append(kwargs["tmux_binary_path"])
        return SimpleNamespace(
            session_id=kwargs.get("session_id", "nas-session"),
            target_profile="unknown", target_rtt_ms=None, target_avg_rtt_ms=None,
            target_jitter_ms=0, target_probe_error_streak=0, target_measured_at=None,
        )

    async def close_session(self, session_id: str) -> None:
        pass

    def serialize_pty(self, pty: PtyInfo) -> str:
        return "{}"

    def deserialize_pty(self, payload: str) -> PtyInfo:
        return PtyInfo("xterm", 24, 80)


def test_upgrade_reprobes_legacy_caches_once_and_retry_keeps_session_path(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'upgrade.db'}")
    database.create_tables()
    key = bytes(range(32))
    connection_id = seed_connection(database, key)
    other_id = seed_connection(database, key)
    with database._engine.begin() as db:
        db.exec_driver_sql("ALTER TABLE connections DROP COLUMN enhanced_remote_dir")
        db.exec_driver_sql(
            "UPDATE connections SET remote_probe_status='verified', remote_arch='x86_64', remote_os='Linux', "
            "enhanced_probe_error='旧临时目录禁止执行'"
        )
        db.exec_driver_sql("UPDATE connections SET enhanced_supported=1, enhanced_probe_error=NULL WHERE id=?", (other_id,))
    ensure_connection_arch_columns(database)

    directory = "/var/tmp/.webssh-gateway-1024"
    manager = RecordingSessionManager(RemoteCapabilities("x86_64", "Linux", True, enhanced_remote_dir=directory))
    state = SimpleNamespace(config=SimpleNamespace(secret_keys=[key]), session_manager=manager,
                            session_broadcaster=SessionBroadcaster())
    user = SimpleNamespace(id=1)
    with database.session() as db:
        for connection in db.scalars(select(Connection)):
            assert connection.remote_os == "Linux"
            assert connection.remote_probe_status == "verified"
            assert not connection.enhanced_supported and connection.enhanced_probe_error is None
        prepared = asyncio.run(prepare_session(connection_id, state=state, user=user, db=db))
        assert prepared.supports_enhanced
    ensure_connection_arch_columns(database)
    with database.session() as db:
        assert db.get(Connection, connection_id).enhanced_remote_dir == directory
        payload = SessionCreateRequest(connection_id=connection_id, enable_enhanced_persistence=True)
        response = asyncio.run(create_session(payload, state=state, user=user, db=db))
        assert response.enhanced_enabled
        assert manager.calls == 1
    expected = f"{directory}/tmux.x86_64"
    with database.session() as db:
        session = db.get(SessionRecord, response.id)
        assert session.tmux_binary_path == expected
        session.status = "disconnected"
        connection = db.get(Connection, connection_id)
        reset_connection_probe(connection)
        assert connection.enhanced_remote_dir is None
        version = connection.remote_probe_version
    manager.result = RemoteCapabilities("x86_64", "Linux", True, enhanced_remote_dir="/tmp/.webssh-gateway-1024")
    asyncio.run(run_connection_probe(database=database, config=state.config, session_manager=manager,
                                     connection_id=connection_id, user_id=1, probe_version=version))
    with database.session() as db:
        assert db.get(Connection, connection_id).enhanced_remote_dir == "/tmp/.webssh-gateway-1024"
        asyncio.run(retry_enhanced_session(response.id, state=state, user=user, db=db))
    assert manager.paths == [expected, expected]


def test_unavailable_directories_still_allow_plain_session(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'plain.db'}")
    database.create_tables()
    key = bytes(range(32))
    connection_id = seed_connection(database, key)
    manager = RecordingSessionManager(RemoteCapabilities("arm64", "Darwin", False, "目标机器临时目录不可写"))
    state = SimpleNamespace(config=SimpleNamespace(secret_keys=[key]), session_manager=manager,
                            session_broadcaster=SessionBroadcaster())
    with database.session() as db:
        response = asyncio.run(create_session(SessionCreateRequest(connection_id=connection_id),
                                              state=state, user=SimpleNamespace(id=1), db=db))
        assert not response.enhanced_enabled
        assert db.get(Connection, connection_id).enhanced_remote_dir is None
        assert manager.paths == [None]


def test_list_localizes_enhanced_error_without_changing_cache(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{tmp_path / 'language.db'}")
    database.create_tables()
    connection_id = seed_connection(database, bytes(range(32)))
    reason = "目标机器临时目录禁止执行文件，无法启用增强持久化连接"
    user = SimpleNamespace(id=1)
    with database.session() as db:
        connection = db.get(Connection, connection_id)
        connection.remote_probe_status = "verified"
        connection.enhanced_probe_error = reason
        db.flush()
        english = list_connections(user=user, db=db, language="en-US")[0]
        chinese = list_connections(user=user, db=db, language="zh-CN")[0]
        assert "does not allow execution" in english.enhanced_probe_error
        assert chinese.enhanced_probe_error == connection.enhanced_probe_error == reason
        assert "enhanced_remote_dir" not in english.model_dump()
