"""Own the writable sandbox disk independently of the VM's boot configuration."""

import asyncio
import json
import shutil
from pathlib import Path

from microsandbox import Image, ImageSource, RootDisk, Snapshot

from ._disk_snapshot import LAYERS_DIRECTORY, DiskImage, extract_disk

_DISK_DIRECTORY = "disk"
_IMPORT_DIRECTORY = "disk.pending"
_SNAPSHOT_ARCHIVE = "disk.tar"
_IMAGE_METADATA = "image.json"
_SOURCE_SANDBOX_ID = "original-id"
_NETWORK_CHANGE_SNAPSHOT = "network-change"


class PersistentDisk:
    def __init__(self, workspace: Path) -> None:
        self.directory = workspace / _DISK_DIRECTORY
        self._staging = workspace / _IMPORT_DIRECTORY
        self._source_marker = self.directory / _SOURCE_SANDBOX_ID

    @property
    def exists(self) -> bool:
        return self.directory.is_dir()

    @property
    def original_id(self) -> str | None:
        if self._source_marker.exists():
            return self._source_marker.read_text()
        return None

    def forget_original(self) -> None:
        self._source_marker.unlink(missing_ok=True)

    def image(self) -> ImageSource:
        metadata = DiskImage(
            *json.loads((self.directory / _IMAGE_METADATA).read_text())
        )
        head = (self.directory / LAYERS_DIRECTORY / metadata.head_file).resolve(
            strict=True
        )
        return Image.oci(
            metadata.reference,
            root_disk=RootDisk.disk(str(head), fstype=metadata.filesystem),
        )

    async def capture(self, sandbox_name: str, sandbox_id: str) -> None:
        # Publish the disk and its source ID together. An interrupted import can
        # be retried from the stopped original until the replacement has booted.
        if self._staging.exists():
            await asyncio.to_thread(shutil.rmtree, self._staging)
        self._staging.mkdir()
        try:
            archive = self._staging / _SNAPSHOT_ARCHIVE
            await Snapshot.create_archive(
                _NETWORK_CHANGE_SNAPSHOT,
                archive,
                from_sandbox=sandbox_name,
                plain_tar=True,
            )
            staged_disk = self._staging / _DISK_DIRECTORY
            staged_disk.mkdir()
            metadata = await asyncio.to_thread(extract_disk, archive, staged_disk)
            (staged_disk / _IMAGE_METADATA).write_text(json.dumps(metadata))
            (staged_disk / _SOURCE_SANDBOX_ID).write_text(sandbox_id)
            staged_disk.rename(self.directory)
        finally:
            await asyncio.to_thread(shutil.rmtree, self._staging)
