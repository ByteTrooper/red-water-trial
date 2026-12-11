from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="redwater", description="Run the Red Water device server")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args(argv)
    from redwater.server import main as serve

    serve(args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
