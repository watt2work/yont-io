"""ASGI test process using disposable, test-only historian fixtures."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "tests")]
from support import install_test_provider  # noqa: E402

install_test_provider()
from yont_io.main import app  # noqa: E402, F401
