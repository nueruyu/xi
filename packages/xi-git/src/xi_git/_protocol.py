from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class PushUpdate:
    branch: str
    commit: str
    creating: bool


def parse_push_update(data: bytes) -> PushUpdate:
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
    return PushUpdate(
        validate_branch_name(ref.removeprefix(b"refs/heads/").decode()),
        new.decode(),
        not old.strip(b"0"),
    )


def _packets(data: bytes) -> list[bytes]:
    packets: list[bytes] = []
    offset = 0
    while offset < len(data):
        if offset + 4 > len(data):
            raise ValueError("Incomplete Git status packet.")
        length = int(data[offset : offset + 4], 16)
        if length == 0:
            offset += 4
            continue
        if length < 4 or offset + length > len(data):
            raise ValueError("Invalid Git status packet.")
        packets.append(data[offset + 4 : offset + length])
        offset += length
    return packets


def push_succeeded(data: bytes, branch: str) -> bool:
    """Recognize a successful report-status response, including sideband."""
    try:
        packets = _packets(data)
        if packets and packets[0][:1] in (b"\x01", b"\x02", b"\x03"):
            if any(packet.startswith(b"\x03") for packet in packets):
                return False
            packets = _packets(
                b"".join(packet[1:] for packet in packets if packet.startswith(b"\x01"))
            )
    except ValueError:
        return False
    lines = [packet.removesuffix(b"\n") for packet in packets]
    return b"unpack ok" in lines and b"ok refs/heads/" + branch.encode() in lines
