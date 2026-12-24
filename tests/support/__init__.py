"""Only test processes install a disposable data provider. Never packaged with the server."""
import sys

from . import historian_factory


def install_test_provider():
    sys.modules["yont_io.demo_seed"] = historian_factory
