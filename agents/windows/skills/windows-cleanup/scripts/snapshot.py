"""Read-only metadata checks for a narrow, local Windows application directory."""
import argparse
import ctypes
import json
import os
import stat
from pathlib import Path
from typing import NamedTuple


class UnsafeTree(ValueError):
    pass


class Stamp(NamedTuple):
    volume: int
    file_id: int
    attributes: int
    size: int
    modified_ns: int


# Reparse point, offline, recall on open, recall on data access.
SKIP = 0x400 | 0x1000 | 0x40000 | 0x400000


def stamp(path):
    # Windows DirEntry.stat may supply zero for inode, volume and link count.
    s = os.lstat(path)
    if s.st_file_attributes & SKIP or not s.st_ino or not s.st_dev:
        raise UnsafeTree('link, placeholder or missing identity')
    if stat.S_ISDIR(s.st_mode):
        # Removing children can legitimately change directory times and size.
        return Stamp(s.st_dev, s.st_ino, s.st_file_attributes, 0, 0)
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise UnsafeTree('shared or non-regular file')
    return Stamp(s.st_dev, s.st_ino, s.st_file_attributes, s.st_size, s.st_mtime_ns)


def check_root(root):
    if os.name != 'nt':
        raise UnsafeTree('requires native Windows')
    if (not root.is_absolute() or len(root.drive) != 2 or len(root.parts) < 3
            or any(part.endswith((' ', '.')) or ':' in part for part in root.parts[1:])):
        raise UnsafeTree('use a narrow absolute local directory')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    if kernel.GetDriveTypeW(root.anchor) != 3:
        raise UnsafeTree('not a fixed local volume')
    fs = ctypes.create_unicode_buffer(32)
    if not kernel.GetVolumeInformationW(root.anchor, None, 0, None, None, None, fs, len(fs)):
        raise ctypes.WinError(ctypes.get_last_error())
    if fs.value != 'NTFS':
        raise UnsafeTree('not NTFS')
    for parent in reversed(root.parents):
        stamp(parent)
    if not stamp(root).attributes & stat.FILE_ATTRIBUTE_DIRECTORY:
        raise UnsafeTree('not a directory')


def capture(root):
    """Return an in-memory map of exact relative strings to metadata, including directories."""
    root = Path(root)
    check_root(root)
    entries = {'.': stamp(root)}
    pending = [root]
    while pending:
        folder = pending.pop()
        with os.scandir(folder) as items:
            for item in items:
                # Inspect the directory entry before opening a possible cloud file.
                if item.stat(follow_symlinks=False).st_file_attributes & SKIP:
                    raise UnsafeTree('linked or offline entry')
                path = Path(item.path)
                info = stamp(path)
                entries[str(path.relative_to(root))] = info
                if info.attributes & stat.FILE_ATTRIBUTE_DIRECTORY:
                    pending.append(path)
    return entries


def checked_path(root, before, approved, relative):
    """Check one explicitly approved file and its ancestors. Not an authorization mechanism."""
    if relative not in approved or relative not in before:
        raise UnsafeTree('not in both manifests')
    info = before[relative]
    if info.attributes & (stat.FILE_ATTRIBUTE_DIRECTORY | stat.FILE_ATTRIBUTE_READONLY | stat.FILE_ATTRIBUTE_SYSTEM):
        raise UnsafeTree('not an ordinary writable file')
    root = Path(root)
    check_root(root)
    path = root / relative
    for component in (*reversed(Path(relative).parents), Path(relative)):
        if stamp(root / component) != before[str(component)]:
            raise UnsafeTree('identity or metadata changed')
    return path


def verify(root, before, removed):
    """Compare against actual successes, not the list of intended actions."""
    after = capture(root)
    if not set(removed).issubset(before):
        raise UnsafeTree('unknown success entry')
    return {
        'unexpected': sum(key not in before for key in after),
        'still_present': sum(key in after for key in removed),
        'missing_or_changed': sum(key not in removed and after.get(key) != info
                                  for key, info in before.items()),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='one application subdirectory')
    args = parser.parse_args()
    try:
        tree = capture(args.root)
    except (OSError, UnsafeTree) as exc:
        parser.exit(2, f'Incomplete scan; stop: {type(exc).__name__} ({getattr(exc, "winerror", None)})\n')
    print(json.dumps({'files': sum(not entry.attributes & stat.FILE_ATTRIBUTE_DIRECTORY
                                   for entry in tree.values()),
                      'logical_bytes': sum(entry.size for entry in tree.values())}))
