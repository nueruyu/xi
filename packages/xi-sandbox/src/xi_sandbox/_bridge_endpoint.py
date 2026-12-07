import hashlib
import os
import stat
from pathlib import Path
from tempfile import gettempdir

_SOCKET_HASH_LENGTH = 32
_SOCKET_SUFFIX = ".sock"
_DARWIN_SOCKADDR_PATH_BYTES = 104


def bridge_socket(directory: Path) -> Path:
    # A private, stable short path also fits Darwin's sockaddr_un.
    parent = Path(gettempdir()) / f"xi-vsock-{os.getuid()}"
    # Include the separator and the terminating NUL in sockaddr_un.
    socket_path_bytes = (
        len(os.fsencode(parent)) + _SOCKET_HASH_LENGTH + len(_SOCKET_SUFFIX) + 2
    )
    if socket_path_bytes >= _DARWIN_SOCKADDR_PATH_BYTES:
        parent = Path("/tmp") / f"xi-vsock-{os.getuid()}"
    parent.mkdir(mode=0o700, exist_ok=True)
    info = parent.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise RuntimeError("Insecure xi vsock directory.")
    name = hashlib.sha256(os.fsencode(directory.resolve())).hexdigest()[
        :_SOCKET_HASH_LENGTH
    ]
    return parent / (name + _SOCKET_SUFFIX)
