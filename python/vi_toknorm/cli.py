"""Read strict UTF-8 from standard input and write the NFC result."""
import argparse
import json
import sys
from dataclasses import asdict

from . import normalize, normalize_with_edits


def main(argv=None):
    parser = argparse.ArgumentParser(prog="vi-toknorm", description=__doc__)
    parser.add_argument("--profile", default="nfc")
    parser.add_argument("--alignment", action="store_true", help="Write JSON with source spans.")
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.buffer.read().decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        print(f"invalid UTF-8 at byte {exc.start}: {exc.reason}", file=sys.stderr)
        return 2
    try:
        if args.alignment:
            result = normalize_with_edits(text, profile=args.profile)
            output = json.dumps(asdict(result), ensure_ascii=False) + "\n"
        else:
            output = normalize(text, profile=args.profile)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    sys.stdout.buffer.write(output.encode("utf-8"))
    return 0
