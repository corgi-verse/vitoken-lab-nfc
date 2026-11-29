"""Read strict UTF-8 from standard input and write the normalized result, or audit/patch Hugging Face tokenizers."""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import (
    audit_tokenizer_json,
    normalize,
    normalize_with_edits,
    patch_tokenizer_json,
)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="vi-toknorm", description=__doc__)
    parser.add_argument("--profile", default="nfc", help="Default: nfc (preserve spelling). Choose tone-placement-v1 explicitly to move tone marks throughout the input.")
    parser.add_argument(
        "--alignment", action="store_true", help="Write JSON with source spans."
    )
    parser.add_argument(
        "--audit-hf-tokenizer",
        type=Path,
        metavar="PATH",
        help="Audit a Hugging Face tokenizer.json file and print JSON report.",
    )
    parser.add_argument(
        "--patch-hf-tokenizer",
        type=Path,
        metavar="PATH",
        help="Ensure a Hugging Face tokenizer.json enforces NFC normalization.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="PATH",
        help="Output path when using --patch-hf-tokenizer (defaults to stdout).",
    )
    args = parser.parse_args(argv)

    if args.audit_hf_tokenizer is not None:
        audit = audit_tokenizer_json(args.audit_hf_tokenizer)
        sys.stdout.buffer.write(
            (json.dumps(asdict(audit), ensure_ascii=False) + "\n").encode("utf-8")
        )
        return 0

    if args.patch_hf_tokenizer is not None:
        try:
            patched = patch_tokenizer_json(
                args.patch_hf_tokenizer,
                output_path=args.output,
                profile=args.profile,
            )
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        if args.output is None:
            sys.stdout.buffer.write(
                (json.dumps(patched, ensure_ascii=False) + "\n").encode("utf-8")
            )
        return 0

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
