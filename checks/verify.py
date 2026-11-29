"""Verify a cleanly installed wheel against Unicode, CPython, and authored probes."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
import unicodedata
from pathlib import Path

from vi_toknorm import (
    UNICODE_VERSION,
    Edit,
    audit_tokenizer_json,
    normalize,
    normalize_with_edits,
    patch_tokenizer_json,
)

VECTOR_SHA256 = "fb9ac8cc154a80cad6caac9897af55a4e75176af6f4e2bb6edc2bf8b1d57f326"
SEED = 20261128


def _verify_alignment_and_edits(source: str, aligned) -> None:
    result = aligned.text
    assert len(aligned.alignment) == len(result)
    assert all(
        ranges and all(0 <= start < end <= len(source) for start, end in ranges)
        for ranges in aligned.alignment
    )
    assert {
        index
        for ranges in aligned.alignment
        for start, end in ranges
        for index in range(start, end)
    } == set(range(len(source)))

    if source == result:
        assert not aligned.changed and aligned.edits == ()
        return

    assert aligned.changed and len(aligned.edits) >= 1
    forward = source
    backward = result
    prev_in = len(source) + 1
    prev_out = len(result) + 1
    for edit in reversed(aligned.edits):
        in_s, in_e = edit.input_span
        out_s, out_e = edit.output_span
        assert 0 <= in_s < in_e <= len(source)
        assert 0 <= out_s < out_e <= len(result)
        assert in_e < prev_in and out_e < prev_out
        prev_in, prev_out = in_s, out_s
        if edit.original is not None or edit.replacement is not None:
            assert edit.original == source[in_s:in_e]
            assert edit.replacement == result[out_s:out_e]
            assert edit.original != edit.replacement
            forward = forward[:in_s] + edit.replacement + forward[in_e:]
            backward = backward[:out_s] + edit.original + backward[out_e:]
    if aligned.edits[0].original is not None:
        assert forward == result
        assert backward == source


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
    profiles = ("nfc-v1", "tone-placement-v1", "strip-diacritics-v1", "teencode-v1")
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
        for prof in profiles[1:]:
            p_res = normalize(source, profile=prof)
            assert normalize(p_res, profile=prof) == p_res, (i, prof)
        if i % 20 == 0:
            for prof in profiles:
                p_res = normalize(source, profile=prof)
                aligned = normalize_with_edits(source, profile=prof, retain_edit_text=True)
                assert aligned.text == p_res and aligned.profile == prof
                _verify_alignment_and_edits(source, aligned)


def curated_checks():
    cases = {
        "A Đẹp  \tไทย👩‍💻\nhttps://a.example/42?X=OK\0": "A Đẹp  \tไทย👩‍💻\nhttps://a.example/42?X=OK\0",
        "a\u0306\u0301": "ắ",
        "\u0344": "\u0308\u0301",
        "가": "가",
        "hòa hoà  ko  Ａ  ﬁ  nam năm nấm": "hòa hoà  ko  Ａ  ﬁ  nam năm nấm",
        "👩a\u0301\u0323": "👩ạ\u0301",
        "\u0315\u0300": "\u0300\u0315",
        "a\u0301 at both ends a\u0323": "á at both ends ạ",
        "": "",
    }
    for source, expected in cases.items():
        assert normalize(source) == normalize(expected) == expected
        with_edits = normalize_with_edits(source, retain_edit_text=True)
        assert with_edits.text == expected and with_edits.offset_units == "code-point"
        assert with_edits.profile == "nfc-v1"
        _verify_alignment_and_edits(source, with_edits)

    assert normalize_with_edits("a\u0306\u0301").alignment == (((0, 3),),)
    assert normalize_with_edits("\u0344").alignment == (((0, 1),), ((0, 1),))
    assert normalize_with_edits("👩a\u0301\u0323").alignment == (
        ((0, 1),),
        ((1, 2), (3, 4)),
        ((2, 3),),
    )
    assert normalize_with_edits("\u0315\u0300").alignment == (((1, 2),), ((0, 1),))
    assert normalize_with_edits("a\u0300").edits[0].original is None
    assert normalize_with_edits("a\u0301 at both ends a\u0323", retain_edit_text=True).edits == (
        Edit((0, 2), (0, 1), "a\u0301", "á"),
        Edit((16, 18), (15, 16), "a\u0323", "ạ"),
    )

    tone_cases = {
        "hoà": "hòa",
        "hoá": "hóa",
        "thuỷ": "thủy",
        "khoẻ": "khỏe",
        "tuỳ": "tùy",
        "huỷ": "hủy",
        "thoả": "thỏa",
        "xoá": "xóa",
        "Hoà Bình": "Hòa Bình",
        "HOÀ": "HÒA",
        "hoa\u0300": "hòa",
        "trư\u0300ơng": "trường",
        "tíêng": "tiếng",
        "trừơng": "trường",
        "ngừơi": "người",
        "đựơc": "được",
        "múôn": "muốn",
        "tùân": "tuần",
        "hòang": "hoàng",
        "tòan": "toàn",
        "họăc": "hoặc",
        "qúy": "quý",
        "qúa": "quá",
        "qủa": "quả",
        "gìa": "già",
        "gía": "giá",
        "gì": "gì",
        "gỉ": "gỉ",
        "giếng": "giếng",
        "giữa": "giữa",
        "giàu": "giàu",
        "qùyên": "quyền",
        "túyêt": "tuyết",
        "khủyu": "khuỷu",
        "ngòai": "ngoài",
        "xóay": "xoáy",
        "thủơ": "thuở",
        "hụê": "huệ",
        "cưả": "cửa",
        "lưả": "lửa",
        "Tôi nhắn bạn qua app 🙂: hoà bình và sức khoẻ!": "Tôi nhắn bạn qua app 🙂: hòa bình và sức khỏe!",
    }
    for source, expected in tone_cases.items():
        assert (
            normalize(source, profile="tone-placement-v1")
            == normalize(expected, profile="tone-placement-v1")
            == expected
        )
        tp_edits = normalize_with_edits(
            source, profile="tone-placement-v1", retain_edit_text=True
        )
        assert tp_edits.text == expected and tp_edits.profile == "tone-placement-v1"
        _verify_alignment_and_edits(source, tp_edits)

    assert normalize_with_edits("hoà", profile="tone-placement-v1").alignment == (
        ((0, 1),),
        ((1, 3),),
        ((2, 3),),
    )
    assert normalize_with_edits("hoa\u0300", profile="tone-placement-v1").alignment == (
        ((0, 1),),
        ((1, 2), (3, 4)),
        ((2, 3),),
    )
    assert normalize_with_edits(
        "hoà bình và văn hoá", profile="tone-placement-v1", retain_edit_text=True
    ).edits == (
        Edit((1, 3), (1, 3), "oà", "òa"),
        Edit((17, 19), (17, 19), "oá", "óa"),
    )

    strip_cases = {
        "Tiếng Việt Đẹp": "Tieng Viet Dep",
        "TRƯỜNG ĐẠI HỌC BÁCH KHOA HÀ NỘI": "TRUONG DAI HOC BACH KHOA HA NOI",
        "a\u0306\u0301": "a",
        "Đa\u0306\u0301k Lă\u0301k": "Dak Lak",
        "hòa hoà": "hoa hoa",
    }
    for source, expected in strip_cases.items():
        assert (
            normalize(source, profile="strip-diacritics-v1")
            == normalize(expected, profile="strip-diacritics-v1")
            == expected
        )
        sd_edits = normalize_with_edits(
            source, profile="strip-diacritics-v1", retain_edit_text=True
        )
        assert sd_edits.text == expected and sd_edits.profile == "strip-diacritics-v1"
        _verify_alignment_and_edits(source, sd_edits)
    assert normalize_with_edits("a\u0306\u0301", profile="strip-diacritics-v1").alignment == (
        ((0, 3),),
    )

    teencode_cases = {
        "ok, mai e qua nha": "ok, mai em qua nha",
        "Ko đc đâu, mk đag bận vs cv trc r!": "Không được đâu, mình đang bận với cv trước rồi!",
        "Mn cho mk hỏi bài tóan này giải ntn z?": "Mọi người cho mình hỏi bài toán này giải như thế nào vậy?",
        "https://ko.example.vn/dc?k=1&e=2": "https://ko.example.vn/dc?k=1&e=2",
        "ko_biet_dc": "ko_biet_dc",
    }
    for source, expected in teencode_cases.items():
        assert (
            normalize(source, profile="teencode-v1")
            == normalize(expected, profile="teencode-v1")
            == expected
        )
        tc_edits = normalize_with_edits(
            source, profile="teencode-v1", retain_edit_text=True
        )
        assert tc_edits.text == expected and tc_edits.profile == "teencode-v1"
        _verify_alignment_and_edits(source, tc_edits)
    assert normalize_with_edits("ko", profile="teencode-v1").alignment == (
        ((0, 2),),
        ((0, 2),),
        ((0, 2),),
        ((0, 2),),
        ((0, 2),),
    )

    for profile in ("accent-restoration", "unknown-profile"):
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
    tp_cli = subprocess.run(
        [*cli, "--profile", "tone-placement-v1"],
        input="hoà bình\n".encode(),
        capture_output=True,
        check=True,
    )
    assert tp_cli.stdout == "hòa bình\n".encode()
    sd_cli = subprocess.run(
        [*cli, "--profile", "strip-diacritics-v1"],
        input="Tiếng Việt Đẹp\n".encode(),
        capture_output=True,
        check=True,
    )
    assert sd_cli.stdout == "Tieng Viet Dep\n".encode()
    tc_cli = subprocess.run(
        [*cli, "--profile", "teencode-v1"],
        input="ok, mai e qua nha, ko trễ\n".encode(),
        capture_output=True,
        check=True,
    )
    assert tc_cli.stdout == "ok, mai em qua nha, không trễ\n".encode()

    # Verify Hugging Face tokenizer.json audit and NFC / tone-placement-v1 normalizer patching
    dummy_hf = {
        "model": {"type": "BPE", "vocab": {"▁hòa": 0, "▁hóa": 1, "▁hoà": 2}},
        "normalizer": None,
    }
    audit_before = audit_tokenizer_json(dummy_hf, name="dummy/bpe")
    assert not audit_before.has_nfc and not audit_before.has_tone_placement
    assert audit_before.vocab_size == 3
    assert audit_before.traditional_tone_vocab_hits == 2
    assert audit_before.new_style_tone_vocab_hits == 1
    patched_hf = patch_tokenizer_json(dummy_hf)
    audit_after = audit_tokenizer_json(patched_hf, name="dummy/bpe")
    assert audit_after.has_nfc and not audit_after.has_tone_placement
    assert patched_hf["normalizer"] == {"type": "NFC"}
    assert patch_tokenizer_json(patched_hf) == patched_hf

    patched_tp = patch_tokenizer_json(dummy_hf, profile="tone-placement-v1")
    audit_tp = audit_tokenizer_json(patched_tp, name="dummy/bpe")
    assert audit_tp.has_nfc and audit_tp.has_tone_placement
    assert patch_tokenizer_json(patched_tp, profile="tone-placement-v1") == patched_tp

    seq_hf = {
        "model": {"type": "BPE", "vocab": {}},
        "normalizer": {
            "type": "Sequence",
            "normalizers": [{"type": "Prepend", "prepend": "▁"}],
        },
    }
    patched_seq = patch_tokenizer_json(seq_hf, profile="tone-placement-v1")
    audit_seq = audit_tokenizer_json(patched_seq)
    assert audit_seq.has_nfc and audit_seq.has_tone_placement
    assert patched_seq["normalizer"]["normalizers"][0] == {"type": "NFC"}
    assert patched_seq["normalizer"]["normalizers"][-1] == {"type": "Prepend", "prepend": "▁"}

    for invalid in (b"x\xffy", b"x\xed\xa0\x80", b"x\xc0\x80", b"x\xe2\x82"):
        rejected = subprocess.run(cli, input=invalid, capture_output=True, check=False)
        assert rejected.returncode == 2 and not rejected.stdout and b"byte 1" in rejected.stderr
    return len(cases) + len(tone_cases) + len(strip_cases) + len(teencode_cases)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("vectors", type=Path)
    args = parser.parse_args()
    rows, comparisons = vector_checks(args.vectors)
    generated_checks()
    print(
        json.dumps(
            {
                "unicode": unicodedata.unidata_version,
                "vector_sha256": VECTOR_SHA256,
                "conformance_rows": rows,
                "nfc_assertions": comparisons,
                "generated_idempotence_and_oracle_cases": 10000,
                "seed": SEED,
                "curated_cases": curated_checks(),
                "invalid_utf8_cases": 4,
            }
        )
    )


if __name__ == "__main__":
    main()
