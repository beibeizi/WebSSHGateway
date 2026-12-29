from __future__ import annotations

import uuid
from typing import Any, NoReturn

from fastapi import Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import AppState, get_current_user, get_db, get_state
from app.core.db import utc_now
from app.core.logging import get_logger
from app.models.connection import Connection
from app.models.session import SessionRecord
from app.schemas.api import SessionCreateRequest, SessionResponse
from app.services.connection_probe import decrypt_connection_auth, get_connection_capabilities
from app.services.enhanced_session import build_remote_binary_path
from app.services.ssh_errors import SSH_CONNECTION_EXCEPTIONS, ssh_error_detail
from app.services.ssh_manager import ManagedSession
from app.services.types import PtyInfo, RemoteCapabilities

logger = get_logger(__name__)


class SessionPrepareResponse(BaseModel):
    connection_id: int
    remote_arch: str
    remote_os: str
    supports_enhanced: bool
    first_time_enhance_available: bool
    should_prompt_enhance: bool


def _raise_target_connection_error(error: Exception, operation: str) -> NoReturn:
    detail = ssh_error_detail(error)
    logger.warning(
        "%s失败，异常类型=%s 详情=%s",
        operation,
        type(error).__name__,
        detail,
    )
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail) from error


def build_session_response(
    record: SessionRecord,
    conn: Connection,
    managed_session: ManagedSession | None = None,
) -> SessionResponse:
    target_profile = managed_session.target_profile if managed_session else "unknown"
    target_rtt_ms = managed_session.target_rtt_ms if managed_session else None
    target_avg_rtt_ms = managed_session.target_avg_rtt_ms if managed_session else None
    target_jitter_ms = managed_session.target_jitter_ms if managed_session else 0
    target_probe_error_streak = managed_session.target_probe_error_streak if managed_session else 0
    target_measured_at = managed_session.target_measured_at if managed_session else None
    return SessionResponse(
        id=record.id,
        connection_id=record.connection_id,
        status=record.status,
        started_at=record.started_at,
        last_activity=record.last_activity,
        host=conn.host,
        username=conn.username,
        name=conn.name,
        note=record.note,
        session_order=record.session_order or 0,
        enhanced_enabled=bool(record.enhanced_enabled),
        remote_arch=conn.remote_arch,
        remote_os=conn.remote_os,
        disconnected_at=record.disconnected_at,
        auto_retry_count=record.auto_retry_count,
        retry_cycle_count=record.retry_cycle_count,
        allow_auto_retry=bool(record.allow_auto_retry),
        target_profile=target_profile,
        target_rtt_ms=target_rtt_ms,
        target_avg_rtt_ms=target_avg_rtt_ms,
        target_jitter_ms=target_jitter_ms,
        target_probe_error_streak=target_probe_error_streak,
        target_measured_at=target_measured_at,
    )


async def _session_target(
    connection_id: int, user_id: int, state: AppState, db: Session
) -> tuple[Connection, dict[str, Any], RemoteCapabilities]:
    conn = db.execute(
        select(Connection).where(Connection.id == connection_id, Connection.user_id == user_id)
    ).scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    auth_payload = decrypt_connection_auth(conn, state.config)
    try:
        result = await get_connection_capabilities(state.session_manager, conn, auth_payload)
    except SSH_CONNECTION_EXCEPTIONS as error:
        _raise_target_connection_error(error, "探测目标机器")
    return conn, auth_payload, result


async def prepare_session(
    connection_id: int,
    state: AppState = Depends(get_state),
    user=Depends(get_current_user),
    db=Depends(get_db),
) -> SessionPrepareResponse:
    conn, _, result = await _session_target(connection_id, user.id, state, db)
    supports_enhanced = result.enhanced_supported
    has_existing_enhanced = db.execute(
        select(SessionRecord.id).where(
            SessionRecord.connection_id == conn.id,
            SessionRecord.user_id == user.id,
            SessionRecord.enhanced_enabled.is_(True),
            SessionRecord.enhanced_fingerprint.is_not(None),
            SessionRecord.tmux_binary_path.is_not(None),
        )
    ).first() is not None
    first_time_enhance_available = supports_enhanced and not conn.enhance_prompt_shown and not has_existing_enhanced
    should_prompt_enhance = supports_enhanced
    logger.info(
        "准备会话 connection_id=%s 系统=%s 架构=%s 支持增强=%s 首次提示=%s",
        conn.id, result.remote_os, result.arch, supports_enhanced, first_time_enhance_available,
    )

    return SessionPrepareResponse(
        connection_id=conn.id,
        remote_arch=result.arch,
        remote_os=result.remote_os,
        supports_enhanced=supports_enhanced,
        first_time_enhance_available=first_time_enhance_available,
        should_prompt_enhance=should_prompt_enhance,
    )


async def create_session(
    payload: SessionCreateRequest,
    state: AppState = Depends(get_state),
    user=Depends(get_current_user),
    db=Depends(get_db),
) -> SessionResponse:
    conn, auth_payload, result = await _session_target(payload.connection_id, user.id, state, db)
    session_manager = state.session_manager
    pty = PtyInfo(term=payload.term, rows=payload.rows, cols=payload.cols)
    enable_enhanced = payload.enable_enhanced_persistence
    logger.info("创建会话 connection_id=%s 启用增强=%s", conn.id, enable_enhanced)
    enhanced_fingerprint = None
    tmux_binary_path = None
    if enable_enhanced:
        if (
            not result.enhanced_supported
            or not result.enhanced_remote_dir
            or not session_manager.resolve_keepalive_binary(result.arch, result.remote_os)
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.enhanced_probe_error or "当前目标机器不支持增强持久化连接",
            )
        try:
            tmux_binary_path = build_remote_binary_path(result.enhanced_remote_dir, result.arch)
        except SSH_CONNECTION_EXCEPTIONS as error:
            _raise_target_connection_error(error, "校验增强组件路径")
        enhanced_fingerprint = f"kp_{conn.id}_{user.id}_{uuid.uuid4().hex}"
        conn.enhance_prompt_shown = True

    max_order = db.execute(
        select(func.max(SessionRecord.session_order)).where(SessionRecord.user_id == user.id)
    ).scalar_one()
    next_order = (max_order or 0) + 1

    try:
        managed = await session_manager.create_session(
            connection=conn,
            auth_payload=auth_payload,
            pty=pty,
            enhanced_enabled=enable_enhanced,
            enhanced_fingerprint=enhanced_fingerprint,
            tmux_binary_path=tmux_binary_path,
        )
    except SSH_CONNECTION_EXCEPTIONS as error:
        _raise_target_connection_error(error, "创建 SSH 会话")

    record = SessionRecord(
        id=managed.session_id,
        connection_id=conn.id,
        user_id=user.id,
        status="active",
        started_at=utc_now(),
        last_activity=utc_now(),
        pty_info=session_manager.serialize_pty(pty),
        note=None,
        session_order=next_order,
        enhanced_enabled=enable_enhanced,
        enhanced_fingerprint=enhanced_fingerprint,
        tmux_binary_path=tmux_binary_path,
        disconnected_at=None,
        auto_retry_count=0,
        retry_cycle_count=0,
        allow_auto_retry=bool(enable_enhanced),
    )
    db.add(record)

    response = build_session_response(record, conn, managed)
    await state.session_broadcaster.broadcast(user.id, response.model_dump_json())
    return response
