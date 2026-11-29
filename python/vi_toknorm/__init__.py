"""Unicode NFC, Vietnamese tone-placement, diacritic-stripping, and teencode normalization with source ranges."""
from dataclasses import dataclass

from . import _native
from .hf import TokenizerAudit, audit_tokenizer_json, patch_tokenizer_json

UNICODE_VERSION = _native.UNICODE_VERSION

__all__ = [
    "UNICODE_VERSION",
    "Edit",
    "NormalizationResult",
    "TokenizerAudit",
    "audit_tokenizer_json",
    "normalize",
    "normalize_with_edits",
    "patch_tokenizer_json",
]

_PROFILES = {
    "nfc": "nfc-v1",
    "nfc-v1": "nfc-v1",
    "tone-placement": "tone-placement-v1",
    "tone-placement-v1": "tone-placement-v1",
    "strip-diacritics": "strip-diacritics-v1",
    "strip-diacritics-v1": "strip-diacritics-v1",
    "teencode": "teencode-v1",
    "teencode-v1": "teencode-v1",
}


@dataclass(frozen=True)
class Edit:
    input_span: tuple[int, int]
    output_span: tuple[int, int]
    original: str | None
    replacement: str | None


@dataclass(frozen=True)
class NormalizationResult:
    text: str
    profile: str
    changed: bool
    warnings: tuple[str, ...]
    edits: tuple[Edit, ...]
    alignment: tuple[tuple[tuple[int, int], ...], ...]
    offset_units: str = "code-point"


def _resolve_profile(profile: str) -> str:
    canonical = _PROFILES.get(profile)
    if canonical is None:
        raise ValueError(f"unsupported normalization profile: {profile!r}")
    return canonical


def _compute_edits(
    text: str,
    normalized: str,
    alignment: tuple[tuple[tuple[int, int], ...], ...],
    retain_edit_text: bool,
) -> tuple[Edit, ...]:
    if normalized == text:
        return ()
    n, m = len(text), len(normalized)
    if m == 0:
        return (
            Edit(
                (0, n),
                (0, 0),
                text if retain_edit_text else None,
                "" if retain_edit_text else None,
            ),
        )
    suffix_min = [n] * (m + 1)
    for j in range(m - 1, -1, -1):
        suffix_min[j] = min(alignment[j][0][0], suffix_min[j + 1])

    cuts = [(0, 0)]
    prefix_max = 0
    for j in range(m):
        prefix_max = max(prefix_max, alignment[j][-1][1])
        if prefix_max == suffix_min[j + 1]:
            cuts.append((prefix_max, j + 1))

    spans: list[tuple[int, int, int, int]] = []
    for (in_a, out_a), (in_b, out_b) in zip(cuts, cuts[1:]):
        if text[in_a:in_b] != normalized[out_a:out_b]:
            if spans and spans[-1][1] == in_a and spans[-1][3] == out_a:
                prev_in_a, _, prev_out_a, _ = spans[-1]
                spans[-1] = (prev_in_a, in_b, prev_out_a, out_b)
            else:
                spans.append((in_a, in_b, out_a, out_b))

    return tuple(
        Edit(
            (in_a, in_b),
            (out_a, out_b),
            text[in_a:in_b] if retain_edit_text else None,
            normalized[out_a:out_b] if retain_edit_text else None,
        )
        for in_a, in_b, out_a, out_b in spans
    )


def normalize(text: str, *, profile: str = "nfc") -> str:
    canonical = _resolve_profile(profile)
    return _native.normalize(text, canonical)


def normalize_with_edits(
    text: str, *, profile: str = "nfc", retain_edit_text: bool = False
) -> NormalizationResult:
    canonical = _resolve_profile(profile)
    normalized, spans = _native.normalize_aligned(text, canonical)
    alignment = tuple(tuple(ranges) for ranges in spans)
    if normalized == text:
        return NormalizationResult(normalized, canonical, False, (), (), alignment)
    edits = _compute_edits(text, normalized, alignment, retain_edit_text)
    return NormalizationResult(normalized, canonical, True, (), edits, alignment)
