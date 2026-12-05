# persistent-storage

Private, quota-bounded binary storage on a trusted local POSIX filesystem.

`PersistentStorage.open(root, limits)` scans existing files to restore usage.
Use one owner process and one storage instance per root. The root and its
ancestors must be controlled by that process; do not share them with untrusted
writers. File keys consist of validated group and file identifiers, not paths.
Directories and files are private (0700 / 0600); symlinks, nonregular files,
hard links and files owned by other users are rejected.

```python
from persistent_storage import FileKey, PersistentStorage, StorageLimits

storage = await PersistentStorage.open(
    root,
    StorageLimits(64 << 20, 1 << 30, 10 << 30, 2 << 30, 100_000),
)
key = FileKey("group", "file")
async with storage.open_writer(key) as writer:
    await writer.write(b"data")
async with storage.open_reader(key, offset=0, length=4) as chunks:
    async for chunk in chunks:
        print(chunk)
```

Writes and quota checks are serialized in worker threads. A rejected chunk does
not change the stored file; an I/O failure can leave a partial write. Closing,
cancellation and exceptions retain previously written bytes. Files cannot be
overwritten or appended after the writer closes. A file in use cannot be
deleted; an active writer cannot be read. Readers return bounded chunks.
Deletion is explicit, and deleting a group releases its quota.

Limits count logical bytes and files. Free-space checks are best effort, not
filesystem reservations; external disk consumers and filesystem metadata can
consume space. The caller decides what to do when storage fails and when to
delete data. No automatic eviction, encryption, multi-process coordination or
power-loss durability is promised.
