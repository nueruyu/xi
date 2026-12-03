from io import BytesIO

from dulwich.errors import GitProtocolError
from dulwich.objects import valid_hexsha
from dulwich.protocol import CAPABILITY_PUSH_OPTIONS, Protocol, extract_capabilities
from dulwich.refs import Ref, check_ref_format

_MAX_BRANCH_NAME_BYTES = 1024
_FLUSH_PACKET = b"0000"


def validate_branch_name(value: object) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value.encode()) > _MAX_BRANCH_NAME_BYTES
    ):
        raise ValueError("Invalid branch.")
    if value.startswith("-") or not check_ref_format(
        Ref(("refs/heads/" + value).encode())
    ):
        raise ValueError("Invalid branch.")
    return value


def parse_push_update(data: bytes) -> tuple[str, str]:
    stream = BytesIO(data)
    try:
        line = Protocol(stream.read, stream.write).read_pkt_line()
        if not line or stream.read(len(_FLUSH_PACKET)) != _FLUSH_PACKET:
            raise ValueError("Push one branch at a time.")
        command, capabilities = extract_capabilities(line.removesuffix(b"\n"))
        old, new, ref = command.split(b" ")
    except GitProtocolError as exc:
        raise ValueError("Invalid Git update.") from exc
    if CAPABILITY_PUSH_OPTIONS in capabilities or b"\n" in line.removesuffix(b"\n"):
        raise ValueError("Unsupported Git push options.")
    if not (
        valid_hexsha(old)
        and valid_hexsha(new)
        and len(old) == len(new)
        and new.strip(b"0")
        and ref.startswith(b"refs/heads/")
    ):
        raise ValueError("Only branch updates are enabled.")
    return validate_branch_name(ref.removeprefix(b"refs/heads/").decode()), new.decode()
