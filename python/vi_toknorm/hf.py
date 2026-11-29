"""Audit and patch Hugging Face `tokenizer.json` artifacts for Vietnamese NFC and tone-placement coverage."""
import copy
import json
from itertools import product
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TONE_PLACEMENT_PROBE_PAIRS: tuple[tuple[str, str], ...] = (
    ("hòa", "hoà"),
    ("hóa", "hoá"),
    ("thủy", "thuỷ"),
    ("khỏe", "khoẻ"),
    ("tùy", "tuỳ"),
    ("hủy", "huỷ"),
    ("thỏa", "thoả"),
    ("xóa", "xoá"),
)

# Standalone Hugging Face normalizer replacement cascade for `tone-placement-v1`:
# 1. Context-free modified vowel clusters & triphthongs
# 2. Open-syllable oa/oe/uy shift to first vowel
# 3. Closed-coda (c, m, n/ng/nh, p, t) and qu-/gi- onset restoration to second vowel
_TONE_PLACEMENT_REPLACE_PAIRS: tuple[tuple[str, str], ...] = (
    # Modified vowel clusters (ươ, iê, yê, uô, uâ, oă, uê, uơ, ưa, uyê)
    ("ừơ", "ườ"),
    ("ứơ", "ướ"),
    ("ửơ", "ưở"),
    ("ữơ", "ưỡ"),
    ("ựơ", "ượ"),
    ("ìê", "iề"),
    ("íê", "iế"),
    ("ỉê", "iể"),
    ("ĩê", "iễ"),
    ("ịê", "iệ"),
    ("ỳê", "yề"),
    ("ýê", "yế"),
    ("ỷê", "yể"),
    ("ỹê", "yễ"),
    ("ỵê", "yệ"),
    ("ùô", "uồ"),
    ("úô", "uố"),
    ("ủô", "uổ"),
    ("ũô", "uỗ"),
    ("ụô", "uộ"),
    ("ùâ", "uầ"),
    ("úâ", "uấ"),
    ("ủâ", "uẩ"),
    ("ũâ", "uẫ"),
    ("ụâ", "uậ"),
    ("òă", "oằ"),
    ("óă", "oắ"),
    ("ỏă", "oẳ"),
    ("õă", "oẵ"),
    ("ọă", "oặ"),
    ("ùê", "uề"),
    ("úê", "uế"),
    ("ủê", "uể"),
    ("ũê", "uễ"),
    ("ụê", "uệ"),
    ("ùơ", "uờ"),
    ("úơ", "uớ"),
    ("ủơ", "uở"),
    ("ũơ", "uỡ"),
    ("ụơ", "uợ"),
    ("ưà", "ừa"),
    ("ưá", "ứa"),
    ("ưả", "ửa"),
    ("ưã", "ữa"),
    ("ưạ", "ựa"),
    ("ùyê", "uyề"),
    ("úyê", "uyế"),
    ("ủyê", "uyể"),
    ("ũyê", "uyễ"),
    ("ụyê", "uyệ"),
    ("ủyu", "uỷu"),
    ("òai", "oài"),
    ("óai", "oái"),
    ("ỏai", "oải"),
    ("õai", "oãi"),
    ("ọai", "oại"),
    ("òay", "oày"),
    ("óay", "oáy"),
    ("ỏay", "oảy"),
    # Step 2: Shift oa/oe/uy tone to first vowel (open-syllable default)
    ("oà", "òa"),
    ("oá", "óa"),
    ("oả", "ỏa"),
    ("oã", "õa"),
    ("oạ", "ọa"),
    ("oè", "òe"),
    ("oé", "óe"),
    ("oẻ", "ỏe"),
    ("oẽ", "õe"),
    ("oẹ", "ọe"),
    ("uỳ", "ùy"),
    ("uý", "úy"),
    ("uỷ", "ủy"),
    ("uỹ", "ũy"),
    ("uỵ", "ụy"),
)

_LEGACY_CODAS = (
    # Step 3a: Restore closed-coda oa/oe/uy (before c/ch, m, n/ng/nh, p, t) to second vowel
    ("òan", "oàn"),
    ("óan", "oán"),
    ("ỏan", "oản"),
    ("õan", "oãn"),
    ("ọan", "oạn"),
    ("òat", "oạt"),
    ("óat", "oát"),
    ("òac", "oạc"),
    ("óac", "oác"),
    ("òam", "oàm"),
    ("óam", "oám"),
    ("òap", "oạp"),
    ("óap", "oáp"),
    ("òen", "oèn"),
    ("óen", "oén"),
    ("ỏen", "oẻn"),
    ("òet", "oẹt"),
    ("óet", "oét"),
    ("ùyn", "uỳn"),
    ("úyn", "uýn"),
    ("ủyn", "uỷn"),
    ("ũyn", "uỹn"),
    ("ụyn", "uỵn"),
    ("ùyt", "uýt"),
    ("úyt", "uýt"),
    ("ụyt", "uỵt"),
    ("úyc", "uýc"),
    ("ụyc", "uỵc"),
)

_ONSET_RESTORE = (
    # Step 3b: Restore qu- and gi- onset + nuclear vowel
    ("qùy", "quỳ"),
    ("qúy", "quý"),
    ("qủy", "quỷ"),
    ("qũy", "quỹ"),
    ("qụy", "quỵ"),
    ("Qùy", "Quỳ"),
    ("Qúy", "Quý"),
    ("Qủy", "Quỷ"),
    ("Qũy", "Quỹ"),
    ("Qụy", "Quỵ"),
    ("qùa", "quà"),
    ("qúa", "quá"),
    ("qủa", "quả"),
    ("qũa", "quã"),
    ("qụa", "quạ"),
    ("Qùa", "Quà"),
    ("Qúa", "Quá"),
    ("Qủa", "Quả"),
    ("Qũa", "Quã"),
    ("Qụa", "Quạ"),
    ("gìa", "già"),
    ("gía", "giá"),
    ("gỉa", "giả"),
    ("gĩa", "giã"),
    ("gịa", "giạ"),
    ("Gìa", "Già"),
    ("Gía", "Giá"),
    ("Gỉa", "Giả"),
    ("Gĩa", "Giã"),
    ("Gịa", "Giạ"),
)


def build_hf_tone_placement_normalizers() -> list[dict[str, Any]]:
    """Build the list of Hugging Face `Replace` normalizer dicts for `tone-placement-v1`."""
    # A case mask belongs to positions, even when the accent moves.
    rules = {}
    for src, dst in _TONE_PLACEMENT_REPLACE_PAIRS:
        _add_case_forms(rules, src, dst)
    for opened, closed in _OPEN_TO_CLOSED.items():
        for coda in "cmnpt":
            _add_case_forms(rules, opened + coda, closed + coda)
    for src, dst in _ONSET_RESTORE:
        _add_case_forms(rules, src.lower(), dst.lower())
    return [{"type": "Replace", "pattern": {"String": src}, "content": dst}
            for src, dst in rules.items()]


_OPEN_TO_CLOSED = {dst: src for src, dst in _TONE_PLACEMENT_REPLACE_PAIRS
                   if len(src) == 2 and src[0] in "ou" and dst[-1] in "aey"}


def _add_case_forms(rules, src, dst):
    for casing in product((str.lower, str.upper), repeat=len(src)):
        key = "".join(case(char) for case, char in zip(casing, src))
        rules[key] = "".join(case(char) for case, char in zip(casing, dst))


def _gpt2_bytes_to_unicode() -> dict[int, str]:
    bs = (
        list(range(ord("!"), ord("~") + 1))
        + list(range(ord("¡"), ord("¬") + 1))
        + list(range(ord("®"), ord("ÿ") + 1))
    )
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {b: chr(c) for b, c in zip(bs, cs, strict=True)}


_B2U = _gpt2_bytes_to_unicode()


def to_byte_level_bpe(text: str) -> str:
    """Convert a UTF-8 string into its GPT-2 / RoBERTa Byte-Level BPE vocab string."""
    return "".join(_B2U[b] for b in text.encode("utf-8"))


@dataclass(frozen=True)
class TokenizerAudit:
    name: str
    model_type: str
    vocab_size: int
    has_nfc: bool
    has_tone_placement: bool
    normalizer_type: str
    traditional_tone_vocab_hits: int
    new_style_tone_vocab_hits: int
    probe_total: int = len(TONE_PLACEMENT_PROBE_PAIRS)


def _normalizer_has_nfc(norm: dict[str, Any] | None) -> bool:
    if not isinstance(norm, dict):
        return False
    ntype = norm.get("type")
    if ntype in ("NFC", "NFKC"):
        return True
    if ntype == "Sequence":
        return any(
            _normalizer_has_nfc(sub) for sub in norm.get("normalizers", [])
        )
    return False


def _normalizer_has_tone_placement(norm: dict[str, Any] | None) -> bool:
    if not isinstance(norm, dict) or norm.get("type") != "Sequence":
        return False
    subs = norm.get("normalizers") or []
    return any(
        isinstance(s, dict)
        and s.get("type") == "Replace"
        and s.get("pattern") == {"String": "oà"}
        and s.get("content") == "òa"
        for s in subs
    )


def _normalizer_summary(norm: dict[str, Any] | None) -> str:
    if norm is None:
        return "None"
    if not isinstance(norm, dict):
        return str(norm)
    ntype = str(norm.get("type", "Unknown"))
    if ntype == "Sequence":
        subs = [
            str(s.get("type", "Unknown"))
            for s in norm.get("normalizers", [])
            if isinstance(s, dict)
        ]
        if len(subs) > 4:
            return f"Sequence[{', '.join(subs[:2])}, ...+{len(subs) - 2}]"
        return f"Sequence[{', '.join(subs)}]"
    return ntype


def _load_json(source: dict[str, Any] | str | Path) -> tuple[dict[str, Any], str]:
    if isinstance(source, dict):
        return source, "in-memory"
    path = Path(source)
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh), path.stem


def audit_tokenizer_json(
    source: dict[str, Any] | str | Path, *, name: str | None = None
) -> TokenizerAudit:
    """Inspect a Hugging Face `tokenizer.json` for NFC normalization and Vietnamese syllable vocabulary coverage."""
    data, default_name = _load_json(source)
    resolved_name = name or default_name
    norm = data.get("normalizer")
    model = data.get("model") or {}
    model_type = str(model.get("type") or "Unknown")
    raw_vocab = model.get("vocab") or {}
    if isinstance(raw_vocab, list):
        vocab_set = {item[0] for item in raw_vocab if isinstance(item, list) and item}
    elif isinstance(raw_vocab, dict):
        vocab_set = set(raw_vocab.keys())
    else:
        vocab_set = set()

    trad_hits = 0
    new_hits = 0
    for trad, new in TONE_PLACEMENT_PROBE_PAIRS:
        if any(
            cand in vocab_set
            for cand in (
                trad,
                "▁" + trad,
                to_byte_level_bpe(trad),
                to_byte_level_bpe(" " + trad),
            )
        ):
            trad_hits += 1
        if any(
            cand in vocab_set
            for cand in (
                new,
                "▁" + new,
                to_byte_level_bpe(new),
                to_byte_level_bpe(" " + new),
            )
        ):
            new_hits += 1

    return TokenizerAudit(
        name=resolved_name,
        model_type=model_type,
        vocab_size=len(vocab_set),
        has_nfc=_normalizer_has_nfc(norm),
        has_tone_placement=_normalizer_has_tone_placement(norm),
        normalizer_type=_normalizer_summary(norm),
        traditional_tone_vocab_hits=trad_hits,
        new_style_tone_vocab_hits=new_hits,
    )


def patch_tokenizer_json(
    source: dict[str, Any] | str | Path,
    output_path: str | Path | None = None,
    *,
    profile: str = "nfc-v1",
) -> dict[str, Any]:
    """Ensure a Hugging Face `tokenizer.json` enforces Unicode NFC (and optionally `tone-placement-v1`)."""
    if profile not in ("nfc", "nfc-v1", "tone-placement", "tone-placement-v1"):
        raise ValueError(f"unsupported HF patch profile: {profile!r}")
    want_tone = profile in ("tone-placement", "tone-placement-v1")

    data, _ = _load_json(source)
    patched = copy.deepcopy(data)
    norm = patched.get("normalizer")

    # Extract existing non-empty normalizer stages
    if norm is None:
        existing_stages: list[dict[str, Any]] = []
    elif isinstance(norm, dict) and norm.get("type") == "Sequence":
        existing_stages = [
            s for s in (norm.get("normalizers") or []) if isinstance(s, dict)
        ]
    elif isinstance(norm, dict):
        existing_stages = [norm]
    else:
        existing_stages = []

    has_nfc = _normalizer_has_nfc(norm)
    # Upgrade only a complete block emitted by our previous compiler. Leave
    # independent third-party Replace stages in their original order.
    if want_tone:
        legacy = [{"type": "Replace", "pattern": {"String": src}, "content": dst}
                  for src, dst in (*_TONE_PLACEMENT_REPLACE_PAIRS, *_LEGACY_CODAS, *_ONSET_RESTORE)]
        for i, stage in enumerate(existing_stages):
            if stage == legacy[0] and existing_stages[i:i + len(legacy)] == legacy:
                del existing_stages[i:i + len(legacy)]
                break

    prefix_stages: list[dict[str, Any]] = []
    if not has_nfc:
        prefix_stages.append({"type": "NFC"})

    tp_rules = build_hf_tone_placement_normalizers() if want_tone else []
    if tp_rules and not any(stage == tp_rules[0] and existing_stages[i:i + len(tp_rules)] == tp_rules
                            for i, stage in enumerate(existing_stages)):
        if has_nfc and existing_stages and existing_stages[0].get("type") in ("NFC", "NFKC"):
            existing_stages = [existing_stages[0], *tp_rules, *existing_stages[1:]]
        else:
            prefix_stages.extend(tp_rules)

    all_stages = [*prefix_stages, *existing_stages]
    if not all_stages:
        patched["normalizer"] = {"type": "NFC"}
    elif len(all_stages) == 1:
        patched["normalizer"] = all_stages[0]
    else:
        patched["normalizer"] = {"type": "Sequence", "normalizers": all_stages}

    if output_path is not None:
        out = Path(output_path)
        out.write_text(
            json.dumps(patched, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return patched
