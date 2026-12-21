import runpy
import socket
import tempfile
import unittest
from pathlib import Path

prepare = runpy.run_path(str(Path(__file__).resolve().parents[1] / "lab/prepare_model_socket.py"))["prepare"]


class ModelSocketTests(unittest.TestCase):
    def test_guest_restart_leaves_a_refused_socket(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "private" / "router.sock"
            self.assertEqual(prepare(path), "absent")
            with socket.socket(socket.AF_UNIX) as listener:
                listener.bind(str(path))
                listener.listen()
                self.assertEqual(prepare(path), "listener_present")
                with listener.accept()[0]:
                    pass
            self.assertTrue(path.exists())
            self.assertEqual(prepare(path), "removed_stale_socket")
            self.assertFalse(path.exists())

    def test_other_files_and_shared_directories_survive(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "private" / "router.sock"
            prepare(path)
            path.write_text("retained")
            with self.assertRaises(PermissionError):
                prepare(path)
            self.assertEqual(path.read_text(), "retained")
            path.parent.chmod(0o755)
            with self.assertRaises(PermissionError):
                prepare(path)
