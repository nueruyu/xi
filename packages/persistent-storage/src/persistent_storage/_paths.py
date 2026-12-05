import os
import re
import stat
from pathlib import Path

from .exceptions import InvalidFileKey, StorageIOError

_DIRECTORY_MODE = 0o700
_FILE_MODE = 0o600
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")


def validate_id(value: str) -> str:
    if not _IDENTIFIER.fullmatch(value):
        raise InvalidFileKey("Invalid storage identifier.")
    return value


def require_private(path: Path, *, directory: bool) -> os.stat_result:
    info = path.lstat()
    valid_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (
        not valid_type
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
        or (not directory and info.st_nlink != 1)
    ):
        raise StorageIOError("Storage contains an unsafe file or directory.")
    return info


def private_directory(path: Path, *, parents: bool = False) -> None:
    path.mkdir(mode=_DIRECTORY_MODE, parents=parents, exist_ok=True)
    require_private(path, directory=True)


def create_file(path: Path) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, _FILE_MODE)
    os.close(fd)
