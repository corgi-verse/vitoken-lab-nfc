"""Verify a cleanly installed wheel against Unicode, CPython, and authored probes."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
import unicodedata
from pathlib import Path

from vi_toknorm import UNICODE_VERSION, normalize, normalize_with_edits

VECTOR_SHA256 = "fb9ac8cc154a80cad6caac9897af55a4e75176af6f4e2bb6edc2bf8b1d57f326"
SEED = 20261128


def vector_checks(vectors):
    raw = vectors.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == VECTOR_SHA256
    assert UNICODE_VERSION == (15, 0, 0) and unicodedata.unidata_version == "15.0.0"
    rows = comparisons = 0
    for original in raw.decode("utf-8").splitlines():
        line = original.split("#", 1)[0].strip()
        if not line or line.startswith("@"):
            continue
        columns = line.split(";")[:5]
        text = ["".join(chr(int(code, 16)) for code in field.split()) for field in columns]
        for source, expected in zip(text, [text[1]] * 3 + [text[3]] * 2, strict=True):
            assert normalize(source) == unicodedata.normalize("NFC", source) == expected, original
            comparisons += 1
        rows += 1
    return rows, comparisons


def generated_checks():
    rng = random.Random(SEED)
    alphabet = "aAbđĐệƯắầ הتカ가👩‍💻\n\t\0\u0344\u0306\u0301\u0323\u0315"
    for i in range(10_000):
        chars = []
        for _ in range(rng.randrange(1, 35)):
            if rng.randrange(3):
                chars.append(rng.choice(alphabet))
            else:
                value = rng.randrange(0x110000 - 0x800)
                chars.append(chr(value if value < 0xD800 else value + 0x800))
        source = "".join(chars)
        result = normalize(source)
        assert result == unicodedata.normalize("NFC", source), i
        assert normalize(result) == result, i
        if i % 20 == 0:
            aligned = normalize_with_edits(source)
            assert aligned.text == result and len(aligned.alignment) == len(result)
            assert all(ranges and all(0 <= start < end <= len(source) for start, end in ranges)
                       for ranges in aligned.alignment)
            assert {index for ranges in aligned.alignment for start, end in ranges
                    for index in range(start, end)} == set(range(len(source)))


def curated_checks():
    cases = {
        "A Đẹp  \tไทย👩‍💻\nhttps://a.example/42?X=OK\0": "A Đẹp  \tไทย👩‍💻\nhttps://a.example/42?X=OK\0",
        "a\u0306\u0301": "ắ", "\u0344": "\u0308\u0301", "가": "가",
        "hòa hoà  ko  Ａ  ﬁ  nam năm nấm": "hòa hoà  ko  Ａ  ﬁ  nam năm nấm",
        "👩a\u0301\u0323": "👩ạ\u0301", "\u0315\u0300": "\u0300\u0315",
        "a\u0301 at both ends a\u0323": "á at both ends ạ", "": "",
    }
    for source, expected in cases.items():
        assert normalize(source) == normalize(expected) == expected
        with_edits = normalize_with_edits(source, retain_edit_text=True)
        assert with_edits.text == expected and with_edits.offset_units == "code-point"
        if source != expected:
            edit, = with_edits.edits
            start, end = edit.output_span
            assert expected[:start] + edit.original + expected[end:] == source
    assert normalize_with_edits("a\u0306\u0301").alignment == (((0, 3),),)
    assert normalize_with_edits("\u0344").alignment == (((0, 1),), ((0, 1),))
    assert normalize_with_edits("👩a\u0301\u0323").alignment == (((0, 1),), ((1, 2), (3, 4)), ((2, 3),))
    assert normalize_with_edits("\u0315\u0300").alignment == (((1, 2),), ((0, 1),))
    assert normalize_with_edits("a\u0300").edits[0].original is None
    for profile in ("tone-placement-v1", "teencode-v1", "strip-diacritics-v1", "accent-restoration"):
        for operation in (normalize, normalize_with_edits):
            try:
                operation("hòa", profile=profile)
            except ValueError as exc:
                assert "unsupported normalization profile" in str(exc)
            else:
                raise AssertionError(profile)
    try:
        normalize("\ud800")
    except UnicodeError:
        pass
    else:
        raise AssertionError("the binding accepted a lone surrogate")
    cli = [str(Path(sys.executable).with_name("vi-toknorm"))]
    passed = subprocess.run(cli, input=b" \ta\xcc\x86\xcc\x81\n", capture_output=True, check=True)
    assert passed.stdout == " \tắ\n".encode()
    aligned = subprocess.run([*cli, "--alignment"], input=b"a\xcc\x80", capture_output=True, check=True)
    assert json.loads(aligned.stdout)["alignment"] == [[[0, 2]]]
    for invalid in (b"x\xffy", b"x\xed\xa0\x80", b"x\xc0\x80", b"x\xe2\x82"):
        rejected = subprocess.run(cli, input=invalid, capture_output=True, check=False)
        assert rejected.returncode == 2 and not rejected.stdout and b"byte 1" in rejected.stderr
    return len(cases)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("vectors", type=Path)
    args = parser.parse_args()
    rows, comparisons = vector_checks(args.vectors)
    generated_checks()
    print(json.dumps({"unicode": unicodedata.unidata_version, "vector_sha256": VECTOR_SHA256,
                      "conformance_rows": rows, "nfc_assertions": comparisons,
                      "generated_idempotence_and_oracle_cases": 10000, "seed": SEED,
                      "curated_cases": curated_checks(), "invalid_utf8_cases": 4}))


if __name__ == "__main__":
    main()
