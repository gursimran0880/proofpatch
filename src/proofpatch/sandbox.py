"""Run commands in a throwaway Docker container that can hurt nothing.

The workspace is streamed into a memory disk inside the container. No folder of this computer is
shared with Docker, and nothing a command writes ever comes back. Only text output returns.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from proofpatch.tools import CommandResult, iter_files

IMAGE = "proofpatch-sandbox:0.1.0"

DOCKERFILE = """\
FROM python:3.13-slim
RUN pip install --no-cache-dir --disable-pip-version-check pytest==9.2.0
"""

_SECRET_NAME = re.compile(r"key|token|secret|passw|credential|auth", re.IGNORECASE)
_KILLED = 137

# "$@" keeps the arguments as separate words: no shell ever parses the model's command.
_ENTRY = (
    "limit=$1; shift; tar -x -f - -C /work "
    "|| { echo 'the project does not fit in the sandbox'; exit 96; }; "
    'cd /work && exec timeout -s KILL "$limit" "$@" < /dev/null'
)


class SandboxError(Exception):
    """The sandbox cannot be used. Nothing was run."""


@dataclass(frozen=True)
class SandboxLimits:
    seconds: int = 60
    memory: str = "512m"
    cpus: str = "1"
    processes: int = 128
    disk: str = "128m"
    output_bytes: int = 2_000_000


def host_environment() -> dict[str, str]:
    """The environment for the Docker client itself, without anything that looks like a key."""
    return {k: v for k, v in os.environ.items() if not _SECRET_NAME.search(k)}


def find_docker() -> str:
    found = os.environ.get("PROOFPATCH_DOCKER") or shutil.which("docker")
    # Windows looks in the current folder first, which may be the untrusted project.
    if found and Path(found).resolve().is_relative_to(Path.cwd().resolve()):
        found = None
    if not found:
        raise SandboxError(
            "Docker was not found. ProofPatch only runs project code inside a Docker sandbox, "
            "so it stopped without running anything.\n"
            "Install Docker Desktop (https://docs.docker.com/get-started/get-docker/), start it, "
            "then run: proofpatch setup\n"
            "If you just installed it, open a new terminal first. If it is somewhere unusual, set "
            "PROOFPATCH_DOCKER to the full path of the docker program."
        )
    return found


def pack(workspace: Path) -> bytes:
    """Archive the regular files of a workspace. Links and secret files are left out here too."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for relative, path in iter_files(workspace):
            data = path.read_bytes()
            entry = tarfile.TarInfo(relative)
            entry.size, entry.mode = len(data), 0o644
            entry.mtime = int(path.stat().st_mtime)
            archive.addfile(entry, io.BytesIO(data))
    return buffer.getvalue()


def _send(pipe, data: bytes) -> None:
    # The container may stop before it has read everything.
    with contextlib.suppress(OSError):
        pipe.write(data)
    with contextlib.suppress(OSError):
        pipe.close()


class _CappedReader(threading.Thread):
    """Drain a pipe but remember only its start and end, so endless output is harmless."""

    def __init__(self, pipe, limit: int) -> None:
        super().__init__(daemon=True)
        self._pipe, self._half = pipe, limit // 2
        self._head, self._tail, self._dropped = bytearray(), bytearray(), 0

    def run(self) -> None:
        while chunk := self._pipe.read1(65_536):
            room = self._half - len(self._head)
            if room > 0:
                self._head += chunk[:room]
                chunk = chunk[room:]
            self._tail += chunk
            if len(self._tail) > self._half * 2:
                cut = len(self._tail) - self._half
                self._dropped += cut
                del self._tail[:cut]

    def text(self) -> str:
        note = f"\n[... {self._dropped} bytes left out ...]\n" if self._dropped else ""
        return self._head.decode("utf-8", "replace") + note + self._tail.decode("utf-8", "replace")


class DockerSandbox:
    def __init__(self, image: str = IMAGE, limits: SandboxLimits | None = None) -> None:
        self.image = image
        self.limits = limits or SandboxLimits()
        self._docker = find_docker()

    def _client(self, *args: str, stdin: str | None = None, timeout: float = 30):
        try:
            return subprocess.run(
                [self._docker, *args],
                input=stdin,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=host_environment(),
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SandboxError(f"Docker did not answer ({type(error).__name__})") from error

    def check(self) -> str:
        """Raise unless Docker is running Linux containers and the image exists."""
        version = self._client("version", "--format", "{{.Server.Version}} {{.Server.Os}}")
        if version.returncode != 0:
            raise SandboxError(
                "Docker is installed but not running, so nothing was run. "
                "Start Docker Desktop and wait until it says it is running."
            )
        number, _, system = version.stdout.strip().partition(" ")
        if system != "linux":
            raise SandboxError("Docker must be set to Linux containers")
        if self._client("image", "inspect", self.image).returncode != 0:
            raise SandboxError(
                f"The sandbox image '{self.image}' is missing. Run: proofpatch setup"
            )
        return number

    def build_image(self) -> None:
        """Download Python and pytest once. This is the only step that uses the network."""
        built = self._client("build", "-t", self.image, "-", stdin=DOCKERFILE, timeout=900)
        if built.returncode != 0:
            raise SandboxError(f"could not build the sandbox image:\n{built.stderr[-1500:]}")

    def command_line(self, name: str, argv: list[str]) -> list[str]:
        limits = self.limits
        return [
            self._docker, "run", "--rm", "--interactive", "--name", name,
            "--pull", "never", "--init",
            "--network", "none",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", "10001:10001",
            "--memory", limits.memory, "--memory-swap", limits.memory,
            "--cpus", limits.cpus, "--pids-limit", str(limits.processes),
            "--log-driver", "none",
            "--tmpfs", f"/work:rw,exec,nosuid,nodev,size={limits.disk},mode=1777",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m,mode=1777",  # noqa: S108
            "--env", "HOME=/tmp", "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--entrypoint", "sh",
            self.image, "-c", _ENTRY, "sh", str(limits.seconds), *argv,
        ]  # fmt: skip

    def run(self, workspace: Path, argv: list[str]) -> CommandResult:
        name = f"proofpatch-{uuid.uuid4().hex[:12]}"
        command = self.command_line(name, argv)
        archive = pack(workspace)
        started = time.monotonic()
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=host_environment(),
            )
        except OSError as error:
            raise SandboxError(f"could not start Docker: {error}") from error
        reader = _CappedReader(process.stdout, self.limits.output_bytes)
        reader.start()
        writer = threading.Thread(target=_send, args=(process.stdin, archive), daemon=True)
        writer.start()
        host_timeout = False
        try:
            # The container stops itself; this longer limit is for a Docker that hangs.
            process.wait(timeout=self.limits.seconds + 30)
        except subprocess.TimeoutExpired:
            host_timeout = True
        finally:
            if process.poll() is None:  # Also reached on Ctrl+C.
                self._client("kill", name)
                process.kill()
                process.wait()
        reader.join(timeout=5)
        seconds = time.monotonic() - started
        output = reader.text()
        if process.returncode == 125:  # Docker itself failed; the command never ran.
            raise SandboxError(f"Docker could not start the sandbox: {output[-500:]}")
        timed_out = host_timeout or (
            process.returncode == _KILLED and seconds >= self.limits.seconds
        )
        if process.returncode == _KILLED and not timed_out:
            output += f"\n[killed: probably over the {self.limits.memory} memory limit]"
        return CommandResult(process.returncode, output, seconds, timed_out)
