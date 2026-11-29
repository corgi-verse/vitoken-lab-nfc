"""Unicode NFC with half-open code-point source ranges."""
from dataclasses import dataclass

from . import _native

UNICODE_VERSION = _native.UNICODE_VERSION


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


def _check_profile(profile):
    if profile != "nfc":
        raise ValueError(f"unsupported normalization profile: {profile!r}")


def normalize(text: str, *, profile: str = "nfc") -> str:
    _check_profile(profile)
    return _native.normalize(text)


def normalize_with_edits(text: str, *, profile: str = "nfc", retain_edit_text: bool = False) -> NormalizationResult:
    _check_profile(profile)
    normalized, spans = _native.normalize_aligned(text)
    alignment = tuple(tuple(ranges) for ranges in spans)
    if normalized == text:
        return NormalizationResult(normalized, "nfc-v1", False, (), (), alignment)
    limit = min(len(text), len(normalized))
    start = 0
    while start < limit and text[start] == normalized[start]:
        start += 1
    suffix = 0
    while suffix < limit - start and text[-suffix - 1] == normalized[-suffix - 1]:
        suffix += 1
    before_end, after_end = len(text) - suffix, len(normalized) - suffix
    edit = Edit((start, before_end), (start, after_end),
                text[start:before_end] if retain_edit_text else None,
                normalized[start:after_end] if retain_edit_text else None)
    return NormalizationResult(normalized, "nfc-v1", True, (), (edit,), alignment)
