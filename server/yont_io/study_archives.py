"""Inspect feedback ZIPs in memory and submit their exact contents to local ClamAV."""

import hashlib
import io
import os
import posixpath
import stat
import struct
import subprocess
import tempfile
import unicodedata
import zipfile
import zlib
from pathlib import Path

from .config import settings

MAX_UPLOAD = 16 * 1024 * 1024
MAX_EXPANDED = 24 * 1024 * 1024
MAX_ENTRIES = 160


class RejectedArchive(ValueError):
    pass


class ScannerUnavailable(Exception):
    pass


def archive_digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect_archive(raw: bytes) -> dict[str, bytes]:
    if len(raw) > MAX_UPLOAD:
        raise RejectedArchive("size")
    files = {}
    paths = set()
    folders = set()
    leaves = set()
    total = 0
    try:
        stream = io.BytesIO(raw)
        # Use the same end record (including ZIP64) as ZipFile before it allocates member objects.
        end = zipfile._EndRecData(stream)
        if not end:
            raise RejectedArchive("structure")
        if end[zipfile._ECD_ENTRIES_TOTAL] > MAX_ENTRIES or end[zipfile._ECD_SIZE] > 1024 * 1024:
            raise RejectedArchive("size")
        with zipfile.ZipFile(stream) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ENTRIES:
                raise RejectedArchive("size")
            for item in entries:
                name = item.orig_filename.removesuffix("/")
                parts = name.split("/")
                mode = stat.S_IFMT(item.external_attr >> 16)
                if (len(name) > 400 or len(parts) > 24 or any(part in {"", ".."} for part in parts)
                        or any(c in name for c in "\\:") or any(ord(c) < 32 or ord(c) == 127 for c in name)
                        or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                        or (mode == stat.S_IFDIR and not item.is_dir())
                        or item.flag_bits & 1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise RejectedArchive("structure")
                name = posixpath.normpath(name)
                if name == "." and not item.is_dir():
                    raise RejectedArchive("structure")
                key = unicodedata.normalize("NFC", name).casefold()
                parents = {key[:i] for i, char in enumerate(key) if char == "/"}
                if key in paths or parents & leaves or (not item.is_dir() and key in folders):
                    raise RejectedArchive("structure")
                paths.add(key)
                folders.update(parents)
                total += item.file_size
                if total > MAX_EXPANDED or item.file_size > MAX_UPLOAD:
                    raise RejectedArchive("size")
                if item.is_dir():
                    if item.file_size:
                        raise RejectedArchive("structure")
                    folders.add(key)
                    continue
                leaves.add(key)
                with archive.open(item) as member:
                    data = member.read(item.file_size + 1)
                    if len(data) != item.file_size:
                        raise RejectedArchive("structure")
                files[name] = data
    except RejectedArchive:
        raise
    except (zipfile.BadZipFile, ValueError, RuntimeError, EOFError, OverflowError, struct.error, zlib.error) as exc:
        raise RejectedArchive("structure") from exc
    if not files:
        raise RejectedArchive("empty")
    return files


def scan_archive(raw: bytes, files: dict[str, bytes]):
    # Generated paths keep member names out of both the filesystem and scanner arguments.
    with tempfile.TemporaryDirectory(prefix="yont-io-scan-") as directory:
        root = Path(directory)
        paths = [root / "upload.zip"]
        paths[0].write_bytes(raw)
        for index, data in enumerate(files.values()):
            if data:  # ClamAV skips empty files.
                path = root / str(index)
                path.write_bytes(data)
                paths.append(path)
        command = [
            "clamscan", "--stdout", "--no-summary", "--official-db-only=yes", "--fail-if-cvd-older-than=14",
            "--alert-exceeds-max=yes", "--alert-encrypted=yes", "--max-filesize=32M", "--max-scansize=64M",
            "--max-files=1024", "--tempdir=" + directory,
        ]
        database = settings.clamav_database
        if database:
            command.append("--database=" + database)
        # Colocated facilities may share a read-only lock directory to bound peak signature memory.
        lock = settings.clamav_lock
        if lock:
            command = ["flock", "--timeout", "45", lock, *command]
        try:
            result = subprocess.run([*command, *paths], capture_output=True, timeout=90, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ScannerUnavailable from exc
        lines = set(result.stdout.splitlines())
        if result.returncode == 1 and any(line.endswith(b" FOUND") for line in lines):
            raise RejectedArchive("detection")
        if result.returncode or any(os.fsencode(path) + b": OK" not in lines for path in paths):
            raise ScannerUnavailable
