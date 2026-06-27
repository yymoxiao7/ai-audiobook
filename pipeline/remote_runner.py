#!/usr/bin/env python3
"""
远程执行辅助模块

通过 SSH/SCP 与 AutoDL 远程交互。
支持两种认证方式：
1. 环境变量 AUTODL_PASSWORD（使用 sshpass 或 expect 自动输入密码）
2. 已配置的 SSH key（无密码登录）
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


class RemoteRunner:
    def __init__(self, config: dict):
        remote = config.get("remote", {})
        self.host = remote.get("host", "connect.weste.seetacloud.com")
        self.port = int(remote.get("port", 37897))
        self.user = remote.get("user", "root")
        self.base_dir = remote.get("base_dir", "/root/GPT-SoVITS")
        self.python = remote.get("python", "/root/miniconda3/bin/python")
        self.password = os.environ.get("AUTODL_PASSWORD") or os.environ.get("SSH_PASSWORD")

        self.ssh_target = f"{self.user}@{self.host}"

    def _ssh_cmd(self, remote_cmd: str) -> list[str]:
        return [
            "ssh",
            "-o", "StrictHostKeyChecking=no",
            "-p", str(self.port),
            self.ssh_target,
            remote_cmd,
        ]

    def _scp_upload_cmd(self, local_path: Path, remote_path: str) -> list[str]:
        return [
            "scp",
            "-o", "StrictHostKeyChecking=no",
            "-P", str(self.port),
            str(local_path),
            f"{self.ssh_target}:{remote_path}",
        ]

    def _scp_download_cmd(self, remote_path: str, local_path: Path) -> list[str]:
        return [
            "scp",
            "-o", "StrictHostKeyChecking=no",
            "-P", str(self.port),
            f"{self.ssh_target}:{remote_path}",
            str(local_path),
        ]

    def _run_expect(self, cmd: list[str], password: str) -> str:
        """使用 expect 自动输入密码"""
        expect_script = f"""
spawn {{*}}$argv
expect "password:"
send "{password}\\r"
expect eof
"""
        with tempfile.NamedTemporaryFile("w", suffix=".exp", delete=False) as f:
            f.write(expect_script)
            exp_file = f.name
        try:
            result = subprocess.run(
                ["expect", exp_file, *cmd],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                raise subprocess.CalledProcessError(result.returncode, cmd, output=result.stdout)
            return result.stdout
        finally:
            os.unlink(exp_file)

    def _run_cmd(self, cmd: list[str]) -> str:
        if self.password:
            if shutil.which("sshpass"):
                cmd = ["sshpass", "-p", self.password, *cmd]
                result = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )
                if result.returncode != 0:
                    raise subprocess.CalledProcessError(result.returncode, cmd, output=result.stdout)
                return result.stdout
            else:
                return self._run_expect(cmd, self.password)
        else:
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                raise subprocess.CalledProcessError(result.returncode, cmd, output=result.stdout)
            return result.stdout

    def run_remote(self, remote_cmd: str) -> str:
        return self._run_cmd(self._ssh_cmd(remote_cmd))

    def upload(self, local_path: Path, remote_path: str) -> None:
        self._run_cmd(self._scp_upload_cmd(local_path, remote_path))

    def download(self, remote_path: str, local_path: Path) -> None:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        self._run_cmd(self._scp_download_cmd(remote_path, local_path))

    def ensure_remote_dir(self, remote_dir: str) -> None:
        self.run_remote(f"mkdir -p {remote_dir}")
