from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import enhanced_session as enhanced


class LocalShell:
    """在测试临时目录内实际执行远端命令，模拟缺少 SFTP 的设备。"""

    shell = ("/bin/sh",)

    async def run(self, command: str, **kwargs) -> SimpleNamespace:
        result = subprocess.run(
            [*self.shell, "-c", command], input=kwargs.get("input"), capture_output=True, check=False, timeout=10
        )
        return SimpleNamespace(exit_status=result.returncode, stdout=result.stdout, stderr=result.stderr)


@pytest.fixture
def private_dir(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setattr(enhanced, "REMOTE_TEMP_DIRS", (str(tmp_path),))
    return tmp_path / f".webssh-gateway-{os.getuid()}"


def test_private_install_reuse_and_restore_after_cleanup(private_dir: Path, tmp_path: Path) -> None:
    client = LocalShell()
    local = tmp_path / "component"
    local.write_bytes(b"#!/bin/sh\necho 'tmux 3.6a'\n")
    selected = asyncio.run(enhanced.probe_remote_enhanced_environment(client))
    assert selected == str(private_dir)
    assert not list(private_dir.iterdir())
    assert private_dir.stat().st_mode & 0o777 == 0o700
    path = enhanced.build_remote_binary_path(selected, "arm64")
    assert asyncio.run(enhanced.ensure_remote_binary(client, local, path)) == "ssh-stream"
    assert asyncio.run(enhanced.ensure_remote_binary(client, local, path)) == "existing"
    assert Path(path).stat().st_mode & 0o777 == 0o700
    Path(path).unlink()
    private_dir.rmdir()
    assert asyncio.run(enhanced.ensure_remote_binary(client, local, path)) == "ssh-stream"
    assert list(private_dir.iterdir()) == [Path(path)]


def test_rejects_shared_or_linked_private_directory(private_dir: Path, tmp_path: Path) -> None:
    private_dir.mkdir(mode=0o700)
    private_dir.chmod(0o755)
    with pytest.raises(enhanced.EnhancedSessionError, match="权限不安全"):
        asyncio.run(enhanced.probe_remote_enhanced_environment(LocalShell()))
    private_dir.rmdir()
    private_dir.symlink_to(tmp_path)
    with pytest.raises(enhanced.EnhancedSessionError, match="权限不安全"):
        asyncio.run(enhanced.probe_remote_enhanced_environment(LocalShell()))


def test_install_rejects_link_and_preserves_target(private_dir: Path, tmp_path: Path) -> None:
    private_dir.mkdir(mode=0o700)
    target = tmp_path / "target"
    target.write_bytes(b"unrelated")
    target.chmod(0o700)
    binary = private_dir / "tmux.aarch64"
    binary.symlink_to(target)
    with pytest.raises(enhanced.EnhancedSessionError, match="权限不安全"):
        asyncio.run(enhanced.ensure_remote_binary(LocalShell(), target, str(binary)))
    assert binary.is_symlink()
    assert target.read_bytes() == b"unrelated"


def test_sftp_uses_private_directory_and_atomic_install(private_dir: Path, tmp_path: Path) -> None:
    uploads: list[Path] = []

    class SftpShell(LocalShell):
        @asynccontextmanager
        async def start_sftp_client(self):
            yield self

        async def put(self, source: str, destination: str) -> None:
            uploads.append(Path(destination))
            shutil.copyfile(source, destination)

    local = tmp_path / "component"
    local.write_bytes(b"#!/bin/sh\necho 'tmux 3.6a'\n")
    binary = private_dir / "tmux.x86_64"
    assert asyncio.run(enhanced.ensure_remote_binary(SftpShell(), local, str(binary))) == "sftp"
    assert len(uploads) == 1 and uploads[0].parent == private_dir
    assert uploads[0].name.startswith("tmux.x86_64.upload-")
    assert list(private_dir.iterdir()) == [binary]
    assert binary.read_bytes() == local.read_bytes()


@pytest.mark.parametrize("directory", ["/var/tmp", "/tmp/../etc", "/tmp/.webssh-gateway-x", "/opt/bin"])
def test_rejects_unapproved_cached_directory(directory: str) -> None:
    with pytest.raises(enhanced.EnhancedSessionError):
        enhanced.build_remote_binary_path(directory, "aarch64")


def test_rejects_other_user_directory(private_dir: Path) -> None:
    wrong_uid = private_dir.with_name(f".webssh-gateway-{os.getuid() + 1}")
    with pytest.raises(enhanced.EnhancedSessionError, match="权限不安全"):
        asyncio.run(enhanced.ensure_remote_binary(LocalShell(), private_dir, f"{wrong_uid}/tmux.x86_64"))
    assert not wrong_uid.exists()


def test_busybox_can_probe_and_install_over_ssh_stream(private_dir: Path, tmp_path: Path, monkeypatch) -> None:
    busybox = shutil.which("busybox")
    if not busybox:
        pytest.skip("本机未安装 BusyBox")
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("ls", "mkdir", "id", "wc", "chmod", "rm", "cat", "mv"):
        (tools / name).symlink_to(busybox)
    monkeypatch.setenv("PATH", str(tools))
    client = LocalShell()
    client.shell = (busybox, "ash")
    selected = asyncio.run(enhanced.probe_remote_enhanced_environment(client))
    assert selected == str(private_dir)
    binary = enhanced.build_remote_binary_path(selected, "x64")
    local = tmp_path / "component"
    local.write_bytes(b"#!/bin/sh\necho 'tmux 3.6a'\n")
    assert asyncio.run(enhanced.ensure_remote_binary(client, local, binary)) == "ssh-stream"
    assert asyncio.run(enhanced.ensure_remote_binary(client, local, binary)) == "existing"


@pytest.mark.parametrize(("arch", "system", "filename"), [
    ("arm64", "Darwin", "keeplive.macos-arm64"),
    ("x64", "Darwin", "keeplive.macos-x86_64"),
    ("aarch64", "Linux", "keeplive.aarch64"),
    ("amd64", "Linux", "keeplive.x86_64"),
])
def test_local_component_is_independent_of_remote_dir(tmp_path: Path, arch: str, system: str, filename: str) -> None:
    assert enhanced.resolve_keepalive_binary(tmp_path, arch, system) is None
    component = tmp_path / filename
    component.touch()
    assert enhanced.resolve_keepalive_binary(tmp_path, arch, system) == component
    assert enhanced.resolve_keepalive_binary(tmp_path, "unsupported", system) is None
