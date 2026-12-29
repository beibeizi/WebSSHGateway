from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select

from app.core.config import AppConfig
from app.core.db import Database, utc_now
from app.models.connection import Connection
from app.services.crypto import CryptoService, EncryptedPayload
from app.services.ssh_errors import ssh_error_detail
from app.services.ssh_manager import SessionManager
from app.services.types import RemoteCapabilities

logger = logging.getLogger(__name__)

PROBE_UNVERIFIED = "unverified"
PROBE_VERIFYING = "verifying"
PROBE_VERIFIED = "verified"
PROBE_FAILED = "failed"
PROBE_STALE = "stale"


def connection_probe_error_detail(error: Exception) -> str:
    return ssh_error_detail(error)


def reset_connection_probe(connection: Connection) -> int:
    connection.remote_probe_status = PROBE_VERIFYING
    connection.remote_probe_error = None
    connection.remote_probe_checked_at = None
    connection.remote_arch = None
    connection.remote_os = None
    connection.enhanced_supported = False
    connection.enhanced_remote_dir = None
    connection.enhanced_probe_error = None
    connection.remote_probe_version = (connection.remote_probe_version or 0) + 1
    return connection.remote_probe_version


def mark_connection_probe_verified(connection: Connection, result: RemoteCapabilities) -> None:
    connection.remote_arch = result.arch
    connection.remote_os = result.remote_os
    connection.remote_probe_status = PROBE_VERIFIED
    connection.remote_probe_error = None
    connection.remote_probe_checked_at = utc_now()
    connection.enhanced_supported = result.enhanced_supported
    connection.enhanced_probe_error = result.enhanced_probe_error
    connection.enhanced_remote_dir = result.enhanced_remote_dir


def mark_connection_probe_failed(connection: Connection, error: Exception | str) -> None:
    connection.remote_probe_status = PROBE_FAILED
    connection.remote_probe_error = error if isinstance(error, str) else connection_probe_error_detail(error)
    connection.remote_probe_checked_at = utc_now()
    connection.enhanced_supported = False
    connection.enhanced_remote_dir = None
    connection.enhanced_probe_error = None


def mark_connection_probe_stale(connection: Connection, reason: str) -> None:
    connection.remote_probe_status = PROBE_STALE
    connection.remote_probe_error = reason
    connection.remote_probe_checked_at = utc_now()


def has_verified_platform_cache(connection: Connection) -> bool:
    return (
        connection.remote_probe_status == PROBE_VERIFIED
        and bool((connection.remote_arch or "").strip())
        and bool((connection.remote_os or "").strip())
    )


def has_verified_enhanced_capability_cache(connection: Connection) -> bool:
    return has_verified_platform_cache(connection) and (
        bool(connection.enhanced_supported and connection.enhanced_remote_dir)
        or connection.enhanced_probe_error is not None
    )


def decrypt_connection_auth(connection: Connection, config: AppConfig) -> dict[str, Any]:
    auth_data = json.loads(connection.auth_data)
    crypto = CryptoService(config.secret_keys)
    decrypted = crypto.decrypt(EncryptedPayload(nonce=auth_data["nonce"], ciphertext=auth_data["ciphertext"]))
    return json.loads(decrypted)


async def detect_connection_capabilities(
    session_manager: SessionManager,
    connection: Connection,
    auth_payload: dict[str, Any],
) -> RemoteCapabilities:
    detect_capabilities = getattr(session_manager, "detect_remote_capabilities", None)
    if callable(detect_capabilities):
        return await detect_capabilities(connection, auth_payload)

    remote_arch, remote_os = await session_manager.detect_remote_platform(connection, auth_payload)
    enhanced_supported = session_manager.resolve_keepalive_binary(remote_arch, remote_os) is not None
    return RemoteCapabilities(remote_arch, remote_os, enhanced_supported)


async def get_connection_capabilities(
    session_manager: SessionManager,
    connection: Connection,
    auth_payload: dict[str, Any],
) -> RemoteCapabilities:
    """准备和创建会话共用同一份探测结果，保留旧平台适配器的缓存语义。"""
    if has_verified_platform_cache(connection):
        arch, remote_os = connection.remote_arch or "", connection.remote_os or ""
        if not callable(getattr(session_manager, "detect_remote_capabilities", None)):
            supported = session_manager.resolve_keepalive_binary(arch, remote_os) is not None
            return RemoteCapabilities(arch, remote_os, supported)
        if has_verified_enhanced_capability_cache(connection):
            return RemoteCapabilities(
                arch, remote_os, connection.enhanced_supported,
                connection.enhanced_probe_error, connection.enhanced_remote_dir,
            )
    result = await detect_connection_capabilities(session_manager, connection, auth_payload)
    mark_connection_probe_verified(connection, result)
    return result


async def run_connection_probe(
    *,
    database: Database,
    config: AppConfig,
    session_manager: SessionManager,
    connection_id: int,
    user_id: int,
    probe_version: int,
) -> None:
    try:
        with database.session() as session:
            connection = session.execute(
                select(Connection).where(Connection.id == connection_id, Connection.user_id == user_id)
            ).scalar_one_or_none()
            if not connection or connection.remote_probe_version != probe_version:
                return
            auth_payload = decrypt_connection_auth(connection, config)
            session.expunge(connection)

        result = await detect_connection_capabilities(
            session_manager,
            connection,
            auth_payload,
        )
    except Exception as error:
        with database.session() as session:
            current = session.execute(
                select(Connection).where(Connection.id == connection_id, Connection.user_id == user_id)
            ).scalar_one_or_none()
            if not current or current.remote_probe_version != probe_version:
                return
            mark_connection_probe_failed(current, error)
        logger.info(
            "connection probe failed connection_id=%s user_id=%s error_type=%s error=%s",
            connection_id,
            user_id,
            type(error).__name__,
            error,
        )
        return

    with database.session() as session:
        current = session.execute(
            select(Connection).where(Connection.id == connection_id, Connection.user_id == user_id)
        ).scalar_one_or_none()
        if not current or current.remote_probe_version != probe_version:
            return
        mark_connection_probe_verified(current, result)
