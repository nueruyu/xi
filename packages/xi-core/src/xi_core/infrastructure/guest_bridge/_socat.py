from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from microsandbox import Network, Sandbox

from ...environment import Environment

IMAGE = "docker.io/alpine/socat@sha256:c95c67c1b4860a195bb2ea1351cb8388e1ec1bf4636633ccac7e0d19661ed5fe"
_ROOT = "/tmp/xi-tools/socat-c95c67c1"

# Collect the loader and resolved libraries in the trusted tool image. The
# private loader runs the same executable on both glibc and musl guests.
_PACK = """
set -eu
mkdir /tmp/bundle
cp -L "$(command -v socat)" /tmp/bundle/program
cp -L /lib/ld-musl-*.so.1 /tmp/bundle/loader
ldd "$(command -v socat)" | awk '$2 == "=>" {print $3}' > /tmp/libraries
while read -r lib; do cp -L "$lib" /tmp/bundle/; done < /tmp/libraries
tar -C /tmp/bundle -czf /tmp/socat.tgz .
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
        archive = Path(directory) / "socat.tgz"
        async with await Sandbox.create(
            f"xi-socat-{uuid4().hex}", image=IMAGE, network=Network.none()
        ) as sandbox:
            source = Environment(sandbox)
            result = await source.execute(["sh", "-ec", _PACK])
            if result.exit_code:
                raise RuntimeError(f"Could not prepare socat: {result.stderr!r}")
            await source.download("/tmp/socat.tgz", archive, max_bytes=16 << 20)
        stage = "/tmp/xi-tools/.socat-" + uuid4().hex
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
