"""Start one installation's loopback mTLS gateway using its private portal proxy credential."""

import argparse
import json
import os
import runpy
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--credentials", type=Path, required=True)
p.add_argument("--pki", type=Path, required=True)
p.add_argument("--bridge", type=Path, required=True)
p.add_argument("--site", required=True)
p.add_argument("--portal-port", type=int, required=True)
p.add_argument("--port", type=int, required=True)
args = p.parse_args()
if args.credentials.stat().st_mode & 0o077:
    raise SystemExit("Private credentials must be owner-only")
os.environ.update(
    YONT_IO_SITE_ID=args.site,
    EDGE_HTTPS_PORT=str(args.port),
    YONT_IO_BACKEND_PORT=str(args.portal_port),
    EDGE_PKI=str(args.pki),
    YONT_IO_PROXY_TOKEN=json.loads(args.credentials.read_text())["proxy"],
)
runpy.run_path(str(args.bridge), run_name="__main__")
