"""Read the file-backed managed-root format exported by Microsandbox 0.7."""

import re
import tarfile
from pathlib import Path
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, Field

_DESCRIPTOR_PATH = re.compile(r"snapshots/snap_[a-zA-Z0-9_-]+/snapshot\.json")
LAYERS_DIRECTORY = "layers"
LayerId = Annotated[str, Field(pattern=r"^layer_[a-zA-Z0-9_-]+$")]


class DiskImage(NamedTuple):
    reference: str
    head_file: str
    filesystem: str


class _Layer(BaseModel):
    layer_id: LayerId
    format: Literal["raw", "qcow2"]

    @property
    def filename(self) -> str:
        return f"{self.layer_id}.{self.format}"


class _FileState(BaseModel):
    kind: Literal["file"]
    layers: list[_Layer]
    head: LayerId
    filesystem: str


class _ManagedRoot(BaseModel):
    layout: Literal["managed"] = "managed"


class _BaseImage(BaseModel):
    reference: str
    manifest_digest: str

    @property
    def pinned_reference(self) -> str:
        repository, _, _ = self.reference.partition("@")
        return f"{repository}@{self.manifest_digest}"


class _DiskSnapshot(BaseModel):
    schema_version: Literal["microsandbox.snapshot/1"] = Field(alias="schema")
    state: _FileState
    root_disk: _ManagedRoot = Field(default_factory=_ManagedRoot)
    image: _BaseImage


def _read_descriptor(archive: tarfile.TarFile) -> _DiskSnapshot:
    matches = [member for member in archive if _DESCRIPTOR_PATH.fullmatch(member.name)]
    if len(matches) != 1 or not matches[0].isfile():
        raise ValueError("Expected one Microsandbox disk snapshot descriptor.")
    descriptor = archive.extractfile(matches[0])
    if descriptor is None:
        raise ValueError("Missing disk snapshot descriptor.")
    with descriptor:
        return _DiskSnapshot.model_validate_json(descriptor.read())


def extract_disk(archive_path: Path, destination: Path) -> DiskImage:
    with tarfile.open(archive_path, "r:") as archive:
        snapshot = _read_descriptor(archive)
        state = snapshot.state
        head = next(
            (layer for layer in state.layers if layer.layer_id == state.head), None
        )
        if head is None:
            raise ValueError("Missing disk snapshot head.")
        for layer in state.layers:
            # qcow2 backing links depend on the original layer filenames.
            member = archive.getmember(f"{LAYERS_DIRECTORY}/{layer.filename}")
            if not member.isfile():
                raise ValueError("Expected a regular disk snapshot layer.")
            archive.extract(member, destination, filter="data")
    return DiskImage(snapshot.image.pinned_reference, head.filename, state.filesystem)
