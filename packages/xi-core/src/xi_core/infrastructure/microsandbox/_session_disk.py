"""Keep the stopped guest's OCI upper disk across changes to its boot configuration."""

import asyncio
import json
import re
import shutil
import tarfile
from pathlib import Path

from microsandbox import Image, ImageSource, RootDisk, Snapshot


def _import_disk(archive: Path, directory: Path) -> None:
    # The SDK's portable disk snapshot contains a pinned OCI base and its ordered
    # writable layers. Keep layer basenames intact for relative qcow2 backing files.
    with tarfile.open(archive, "r:") as source:
        descriptors = [
            member
            for member in source.getmembers()
            if re.fullmatch(
                r"snapshots/snap_[a-zA-Z0-9_-]+/snapshot\.json", member.name
            )
        ]
        if len(descriptors) != 1 or not descriptors[0].isfile():
            raise ValueError("Expected one Microsandbox disk snapshot.")
        stream = source.extractfile(descriptors[0])
        if stream is None:
            raise ValueError("Missing disk snapshot descriptor.")
        manifest = json.load(stream)
        state = manifest["state"]
        if (
            manifest["schema"] != "microsandbox.snapshot/1"
            or state["kind"] != "file"
            or manifest.get("root_disk", {"layout": "managed"})["layout"] != "managed"
        ):
            raise ValueError("Unsupported session disk snapshot format.")
        head = None
        for layer in state["layers"]:
            name = f"{layer['layer_id']}.{layer['format']}"
            if not re.fullmatch(r"layer_[a-zA-Z0-9_-]+\.(raw|qcow2)", name):
                raise ValueError("Invalid disk snapshot layer.")
            member = source.getmember("layers/" + name)
            if not member.isfile():
                raise ValueError("Missing disk snapshot layer.")
            source.extract(member, directory, filter="data")
            if layer["layer_id"] == state["head"]:
                head = name
        if not head:
            raise ValueError("Missing disk snapshot head.")
        image = manifest["image"]
        reference = image["reference"].split("@", 1)[0] + "@" + image["manifest_digest"]
        (directory / "image.json").write_text(
            json.dumps([reference, head, state["filesystem"]])
        )


async def preserve_disk(name: str, identity: str, path: Path) -> None:
    # Publish only a complete disk. The original named VM stays intact on failure.
    stage = path / "disk.pending"
    if stage.exists():
        await asyncio.to_thread(shutil.rmtree, stage)
    stage.mkdir()
    try:
        archive = stage / "disk.tar"
        await Snapshot.create_archive(
            "network-change", archive, from_sandbox=name, plain_tar=True
        )
        disk = stage / "disk"
        disk.mkdir()
        await asyncio.to_thread(_import_disk, archive, disk)
        (disk / "original-id").write_text(identity)
        disk.rename(path / "disk")
    finally:
        await asyncio.to_thread(shutil.rmtree, stage)


def session_disk(path: Path) -> ImageSource:
    disk = path / "disk"
    reference, head, fstype = json.loads((disk / "image.json").read_text())
    return Image.oci(
        reference,
        root_disk=RootDisk.disk(
            str((disk / "layers" / head).resolve(strict=True)), fstype=fstype
        ),
    )
