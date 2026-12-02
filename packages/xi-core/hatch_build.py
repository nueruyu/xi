"""Build self-contained Linux guest programs for the two Microsandbox architectures."""

import os
import subprocess
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class GuestBuild(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        package = Path(self.root) / "src/xi_core/infrastructure/guest_bridge"
        output = package / "_bin"
        output.mkdir(exist_ok=True)
        for arch in ("amd64", "arm64"):
            name = f"xic-linux-{arch}"
            subprocess.run(
                [
                    "go",
                    "build",
                    "-trimpath",
                    "-buildvcs=false",
                    "-ldflags=-s -w",
                    "-o",
                    str(output / name),
                    ".",
                ],
                cwd=package,
                env={**os.environ, "GOOS": "linux", "GOARCH": arch, "CGO_ENABLED": "0"},
                check=True,
            )
            build_data["force_include"][str(output / name)] = (
                f"xi_core/infrastructure/guest_bridge/_bin/{name}"
            )
