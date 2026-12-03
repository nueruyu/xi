from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from microsandbox import Network, Sandbox

from .._environment import Environment

_IMAGE_DIGEST = "c95c67c1b4860a195bb2ea1351cb8388e1ec1bf4636633ccac7e0d19661ed5fe"
_IMAGE = f"docker.io/alpine/socat@sha256:{_IMAGE_DIGEST}"
_GUEST_TOOLS_PATH = "/tmp/xi-tools"
_ROOT = f"{_GUEST_TOOLS_PATH}/socat-{_IMAGE_DIGEST[:8]}"
_ARCHIVE_NAME = "socat.tgz"
_SOURCE_ARCHIVE = f"/tmp/{_ARCHIVE_NAME}"
_MAX_ARCHIVE_BYTES = 16 * 1024 * 1024

# Collect the loader and resolved libraries in the trusted tool image. The
# private loader runs the same executable on both glibc and musl guests.
_PACK = """
set -eu
mkdir /tmp/bundle
cp -L "$(command -v socat)" /tmp/bundle/program
cp -L /lib/ld-musl-*.so.1 /tmp/bundle/loader
ldd "$(command -v socat)" | awk '$2 == "=>" {print $3}' > /tmp/libraries
while read -r lib; do cp -L "$lib" /tmp/bundle/; done < /tmp/libraries
tar -C /tmp/bundle -czf "$1" .
"""


async def socat_command(env: Environment) -> list[str]:
    native = await env.execute(
        ["sh", "-c", "socat -V 2>/dev/null | grep -w WITH_VSOCK"]
    )
    if native.exit_code == 0:
        return ["socat"]
    bundled = [_ROOT + "/loader", "--library-path", _ROOT, _ROOT + "/program"]
    if (await env.execute(["test", "-x", bundled[-1]])).exit_code == 0:
        return bundled
    with TemporaryDirectory(prefix="xi-socat-") as directory:
        archive = Path(directory) / _ARCHIVE_NAME
        async with await Sandbox.create(
            f"xi-socat-{uuid4().hex}", image=_IMAGE, network=Network.none()
        ) as sandbox:
            source = Environment(sandbox)
            result = await source.execute(
                ["sh", "-ec", _PACK, "xi-socat", _SOURCE_ARCHIVE]
            )
            if result.exit_code:
                raise RuntimeError(f"Could not prepare socat: {result.stderr!r}")
            await source.download(
                _SOURCE_ARCHIVE, archive, max_bytes=_MAX_ARCHIVE_BYTES
            )
        stage = f"{_GUEST_TOOLS_PATH}/.socat-{uuid4().hex}"
        await env.copy_from_host(archive, stage + ".tgz")
        result = await env.execute(
            [
                "sh",
                "-ec",
                'mkdir "$1"; tar -C "$1" -xzf "$1.tgz"; mv "$1" "$2"; rm "$1.tgz"',
                "sh",
                stage,
                _ROOT,
            ]
        )
        if result.exit_code:
            raise RuntimeError(f"Could not install socat: {result.stderr!r}")
    return bundled
