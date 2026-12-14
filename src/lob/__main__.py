"""Replay synthetic commands from standard input."""

import argparse
import sys

from .protocol import parse, replay


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true", help="emit every resulting book")
    args = parser.parse_args()
    try:
        commands = [parse(line.decode("ascii")) for line in sys.stdin.buffer]
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    sys.stdout.buffer.write(replay(commands, args.audit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
