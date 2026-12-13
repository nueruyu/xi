"""Narrow, offline Harbor environment probe; not a production provider."""

import tarfile
from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from harbor.environments.base import BaseEnvironment, ExecResult
from harbor.environments.capabilities import (
    EnvironmentCapabilities,
    EnvironmentResourceCapabilities,
)
from harbor.models.task.config import NetworkMode, NetworkPolicy
from harbor.models.trial.paths import EnvironmentPaths
from xi_sandbox import Sandbox, SandboxConfig, SandboxManager

_TRANSFER_LIMIT_BYTES = 5 * 1024 * 1024
_COMMAND_TIMEOUT_SECONDS = 300


class MicrosandboxEnvironment(BaseEnvironment):
    """Prove that Harbor can grade files in a reopened xi-owned sandbox."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        config = self.task_env_config
        assert config.docker_image is not None
        assert isinstance(self._effective_cpus, int)
        assert self._effective_memory_mb is not None
        self._config = SandboxConfig(
            image=config.docker_image,
            cpus=self._effective_cpus,
            memory_mib=self._effective_memory_mb,
        )
        self._manager = SandboxManager(self.trial_paths.trial_dir / ".xi-sandbox")
        self._name = uuid4().hex
        self._context: AbstractAsyncContextManager[Sandbox] | None = None
        self._sandbox: Sandbox | None = None

    @staticmethod
    def type() -> str:
        return "xi-microsandbox-probe"

    @property
    def capabilities(self) -> EnvironmentCapabilities:
        return EnvironmentCapabilities(disable_internet=True)

    @classmethod
    def resource_capabilities(cls) -> EnvironmentResourceCapabilities:
        return EnvironmentResourceCapabilities(cpu_limit=True, memory_limit=True)

    def validate_network_policy_support(
        self, network_policy: NetworkPolicy | None = None
    ) -> None:
        super().validate_network_policy_support(network_policy)
        policy = network_policy or self.network_policy
        if policy.network_mode != NetworkMode.NO_NETWORK:
            raise ValueError("The probe supports only offline execution.")

    def _validate_definition(self) -> None:
        config = self.task_env_config
        if not config.docker_image:
            raise ValueError("The probe requires a prebuilt OCI image.")
        if not config.workdir or not PurePosixPath(config.workdir).is_absolute():
            raise ValueError("The probe requires an explicit absolute workdir.")
        if not isinstance(self._effective_cpus, int) or self._effective_cpus < 1:
            raise ValueError("The probe requires a positive whole CPU count.")
        if self._effective_memory_mb is None or self._effective_memory_mb < 1:
            raise ValueError("The probe requires a positive memory limit.")
        if config.storage_mb is not None:
            raise ValueError("The probe cannot enforce a storage quota.")
        if self._host_mounts or self._persistent_env:
            raise ValueError("The probe does not support mounts or startup env vars.")
        if any(
            (self.environment_dir / filename).exists()
            for filename in ("Dockerfile", "docker-compose.yaml", "docker-compose.yml")
        ):
            raise ValueError("The probe does not build images or run Compose.")

    @property
    def _guest(self) -> Sandbox:
        if self._sandbox is None:
            raise RuntimeError("No running probe sandbox.")
        return self._sandbox

    async def _open(self) -> None:
        if self._context is not None:
            raise RuntimeError("The probe sandbox is already open.")
        context = self._manager.open(self._name, self._config)
        self._sandbox = await context.__aenter__()
        self._context = context

    async def _close(self) -> None:
        context, self._context = self._context, None
        self._sandbox = None
        if context is not None:
            await context.__aexit__(None, None, None)

    async def start(self, force_build: bool) -> None:
        if force_build:
            raise ValueError("The probe uses prebuilt images only.")
        try:
            await self._open()
            await self._require(("test", "-d", self.task_env_config.workdir or ""))
            if (await self._require(("id", "-u"))).strip() != "0":
                raise RuntimeError("The probe requires a root guest user.")
            await self._upload_environment_dir_after_start()
            paths = EnvironmentPaths.for_os(self.os)
            result = await self.ensure_dirs(
                [paths.agent_dir, paths.verifier_dir, paths.artifacts_dir]
            )
            if result is not None and result.return_code != 0:
                raise RuntimeError(f"Could not initialize Harbor logs: {result.stderr}")
        except BaseException:
            await self.stop(delete=True)
            raise

    async def restart(self) -> None:
        """Simulate closing a Run and reopening the same persistent workspace."""
        await self._close()
        await self._open()

    async def stop(self, delete: bool) -> None:
        try:
            await self._close()
        finally:
            if delete:
                await self._manager.delete(self._name)

    async def _require(self, argv: Sequence[str]) -> str:
        result = await self._guest.execute(
            argv, cwd="/", timeout=_COMMAND_TIMEOUT_SECONDS
        )
        if result.exit_code != 0:
            raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
        return result.stdout.decode("utf-8", errors="replace")

    async def exec(
        self,
        command: str,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        timeout_sec: int | None = None,
        user: str | int | None = None,
    ) -> ExecResult:
        if self._resolve_user(user) not in (None, "root", 0, "0"):
            raise ValueError("The probe supports only the root guest user.")
        merged = self._merge_env(env) or {}
        result = await self._guest.execute(
            ["env", "--", *[f"{k}={v}" for k, v in merged.items()], "sh", "-c", command],
            cwd=cwd or self.task_env_config.workdir,
            timeout=timeout_sec if timeout_sec is not None else _COMMAND_TIMEOUT_SECONDS,
        )
        return ExecResult(
            stdout=result.stdout.decode("utf-8", errors="replace"),
            stderr=result.stderr.decode("utf-8", errors="replace"),
            return_code=result.exit_code,
        )

    async def upload_file(self, source_path: Path | str, target_path: str) -> None:
        await self._require(("mkdir", "-p", "--", str(PurePosixPath(target_path).parent)))
        await self._guest.copy_from_host(Path(source_path), target_path)

    async def upload_dir(self, source_dir: Path | str, target_dir: str) -> None:
        guest_archive = f"/tmp/xi-harbor-{uuid4().hex}.tar.gz"
        try:
            with TemporaryDirectory() as temporary:
                archive = Path(temporary) / "upload.tar.gz"
                with tarfile.open(archive, "w:gz") as tar:
                    tar.add(source_dir, arcname=".")
                await self.upload_file(archive, guest_archive)
            await self._require(("mkdir", "-p", "--", target_dir))
            await self._require(("tar", "-xzf", guest_archive, "-C", target_dir))
        finally:
            try:
                await self._require(("rm", "-f", "--", guest_archive))
            except Exception:
                self.logger.warning("Could not remove guest transfer archive", exc_info=True)

    async def download_file(self, source_path: str, target_path: Path | str) -> None:
        destination = Path(target_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent) as temporary:
            staged = Path(temporary) / "download"
            await self._guest.download(
                source_path, staged, max_bytes=_TRANSFER_LIMIT_BYTES
            )
            staged.replace(destination)

    async def download_dir(self, source_dir: str, target_dir: Path | str) -> None:
        # Harbor owns the tar download and safe extraction implementation.
        await self.download_dir_with_exclusions(
            source_dir=source_dir, target_dir=target_dir, exclude=[]
        )
