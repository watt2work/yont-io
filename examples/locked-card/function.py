from packaging import __version__
from packaging.version import Version


def run(selection):
    return {"count": len(selection["samples"]), "dependency_version": str(Version(__version__))}
