"""Audit and patch Hugging Face `tokenizer.json` artifacts for Vietnamese NFC and tone-placement coverage."""
import copy
import json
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
        normalizer_type=_normalizer_summary(norm),
        traditional_tone_vocab_hits=trad_hits,
        new_style_tone_vocab_hits=new_hits,
    )


def patch_tokenizer_json(
    source: dict[str, Any] | str | Path,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Ensure a Hugging Face `tokenizer.json` enforces Unicode NFC at the start of its normalizer pipeline."""
    data, _ = _load_json(source)
    patched = copy.deepcopy(data)
    norm = patched.get("normalizer")
    if _normalizer_has_nfc(norm):
        pass
    elif norm is None:
        patched["normalizer"] = {"type": "NFC"}
    elif isinstance(norm, dict) and norm.get("type") == "Sequence":
        sub_list = list(norm.get("normalizers") or [])
        if not sub_list:
            patched["normalizer"] = {"type": "NFC"}
        else:
            patched["normalizer"] = {
                "type": "Sequence",
                "normalizers": [{"type": "NFC"}, *sub_list],
            }
    elif isinstance(norm, dict):
        patched["normalizer"] = {
            "type": "Sequence",
            "normalizers": [{"type": "NFC"}, norm],
        }
    else:
        patched["normalizer"] = {"type": "NFC"}

    if output_path is not None:
        out = Path(output_path)
        out.write_text(
            json.dumps(patched, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return patched
