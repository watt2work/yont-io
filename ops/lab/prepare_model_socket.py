"""Prepare the private SSH forward on the Podman guest after a restart."""

import os
import socket
import stat
import sys
from pathlib import Path


def prepare(path):
    path.parent.mkdir(mode=0o700, exist_ok=True)
    parent = path.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        raise PermissionError(f"Unexpected ownership or mode on {path.parent}")
    try:
        original = path.lstat()
    except FileNotFoundError:
        return "absent"
    if not stat.S_ISSOCK(original.st_mode) or original.st_uid != os.getuid():
        raise PermissionError(f"Unexpected file at {path}")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        probe.settimeout(2)
        try:
            probe.connect(str(path))
        except ConnectionRefusedError:
            if not os.path.samestat(original, path.lstat()):
                raise RuntimeError(f"Socket changed while probing {path}") from None
            path.unlink()
            return "removed_stale_socket"
    return "listener_present"


if __name__ == "__main__":
    print(prepare(Path(sys.argv[1])))
