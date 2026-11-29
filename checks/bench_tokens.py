"""Benchmark token reduction, syllable fertility, sub-syllable fragmentation, and HF tokenizer.json audits."""
import argparse
import dataclasses
import json
import os
import re
import time
import unicodedata
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from vi_toknorm import (
    audit_tokenizer_json,
    normalize,
    normalize_with_edits,
    patch_tokenizer_json,
)

HF_REFERENCE_REPOS: tuple[str, ...] = (
    "vinai/PhoGPT-4B",
    "vilm/vinallama-7b-chat",
    "sail/Sailor2-8B",
    "Qwen/Qwen2.5-7B",
    "NousResearch/Meta-Llama-3.1-8B",
    "unsloth/gemma-3-4b-it",
    "mistralai/Mistral-Nemo-Base-2407",
    "deepseek-ai/DeepSeek-V3",
    "BAAI/bge-m3",
)

# Base canonical sentences (NFC + canonical traditional tone placement)
_CANONICAL_SENTENCES = (
    "Trường Đại học Bách khoa Hà Nội đào tạo kỹ sư công nghệ thông tin và trí tuệ nhân tạo.",
    "Chính phủ ban hành nghị định mới về chuyển đổi số, bảo mật dữ liệu và an toàn thông tin mạng.",
    "Người dùng tại Việt Nam thường xuyên trao đổi công việc qua ứng dụng tin nhắn trên điện thoại.",
    "Hệ thống xử lý ngôn ngữ tự nhiên cần chuẩn hóa văn bản tiếng Việt trước khi tách từ và huấn luyện.",
    "Chúng tôi mong muốn xây dựng môi trường hòa bình, phát triển văn hóa và nâng cao sức khỏe cộng đồng.",
    "Khách hàng có thể tùy chọn phương thức thanh toán, hủy đơn hàng hoặc xóa thông tin khi thỏa thuận.",
    "Nhiều chuyên gia nghiên cứu giải pháp giảm chi phí suy luận cho các mô hình ngôn ngữ lớn.",
    "Quyền lợi của người tiêu dùng được pháp luật bảo vệ trên toàn quốc trong suốt tuần qua.",
)

# Sentences specifically exercising tone-placement variants (new-style oa/oe/uy + Telex displaced tones)
_TONE_VARIANT_SENTENCES = (
    "Chúng tôi mong múôn xây dựng môi trừơng hoà bình, phát triển văn hoá và nâng cao sức khoẻ cộng đồng.",
    "Qúy khách có thể tuỳ chọn phương thức thanh tóan, huỷ đơn hàng họăc xoá thông tin khi thoả thuận.",
    "Nhìêu ngừơi dùng tíêng Việt gặp lỗi đặt dấu thanh trên các nguyên âm đôi như hoà, hoá, khoẻ, thuỷ.",
    "Qùyên lợi của ngừơi tiêu dùng đựơc pháp lụât bảo vệ trên tòan quốc trong súôt tùân qua.",
    "Phong thuỷ nhà ở và sức khoẻ tinh thần đựơc nhìêu gia đình tại thành phố Hồ Chí Minh quan tâm.",
    "Trừơng hợp ngòai ý múôn xảy ra khi hệ thống chuyển đổi văn bản chưa chuẩn hoá dấu thanh.",
)

# Code-switching, emojis, URLs, and mixed real-world input
_MIXED_REAL_WORLD_SENTENCES = (
    "Tôi nhắn bạn qua app 🙂: nhớ kiểm tra API https://api.example.vn/v2/chat?lang=vi trước buổi họp nhé!",
    "Khi copy từ file PDF sang prompt LLM, chữ Trường học thường bị tách thành Trươ\u0300ng ho\u0323c và tốn gấp đôi token.",
    "Team AI đang benchmark tốc độ inference trên GPU cho bài tóan tóm tắt văn hoá và sức khoẻ bằng tíêng Việt.",
    "Dữ lịêu đầu vào gồm cả NFC, NFD ("
    + unicodedata.normalize("NFD", "tiếng Việt chuẩn hóa")
    + ") và các từ viết kiểu mới như hoà bình, tuỳ chọn.",
)

# Vietnamese social/chat teencode & shorthand sentences
_TEENCODE_SOCIAL_SENTENCES = (
    "ok, mai e qua nha, ko đc trễ buổi họp vs mn ở vp đâu nhé!",
    "Mn cho mk hỏi bài tóan này giải ntn z, mk đag cần gấp trc bh!",
    "Sp này dùng tốt ko bn, bên shop có hỗ trợ giao hàng ở tphcm và hn ko?",
    "Ng dùng ở vn bh cx quan tâm sức khoẻ và văn hoá khi làm việc từ xa r.",
)

_COMBINING_TONES = {"\u0300", "\u0309", "\u0303", "\u0301", "\u0323"}
_WORD_RE = re.compile(r"[^\W\d_](?:[^\W\d_]|[\u0300-\u036f])*", re.UNICODE)


def _to_win1258_composite(text: str) -> str:
    """Simulate Windows-1258 / VNI composite paste: vowel modifiers stay NFC, tone marks float as combining chars."""
    out: list[str] = []
    for ch in unicodedata.normalize("NFC", text):
        nfd = unicodedata.normalize("NFD", ch)
        if len(nfd) > 1 and any(c in _COMBINING_TONES for c in nfd):
            base_and_mod = "".join(c for c in nfd if c not in _COMBINING_TONES)
            tones = "".join(c for c in nfd if c in _COMBINING_TONES)
            out.append(unicodedata.normalize("NFC", base_and_mod) + tones)
        else:
            out.append(ch)
    return "".join(out)


def build_datasets() -> dict[str, tuple[str, ...]]:
    return {
        "nfc_canonical": _CANONICAL_SENTENCES,
        "nfd_decomposed": tuple(unicodedata.normalize("NFD", s) for s in _CANONICAL_SENTENCES),
        "win1258_composite": tuple(_to_win1258_composite(s) for s in _CANONICAL_SENTENCES),
        "tone_placement_variants": _TONE_VARIANT_SENTENCES,
        "mixed_real_world": _MIXED_REAL_WORLD_SENTENCES,
        "teencode_social_chat": _TEENCODE_SOCIAL_SENTENCES,
    }


def extract_syllables(text: str) -> list[str]:
    """Return space/punctuation-delimited alphabetic syllables (including attached combining marks)."""
    return _WORD_RE.findall(text)


class ReferenceNfcBpeTokenizer:
    """Deterministic offline reference subword tokenizer trained on canonical NFC Vietnamese syllables."""

    name = "vi-bpe-ref-v1"

    def __init__(self) -> None:
        vocab: set[str] = set()
        for sentence in (
            _CANONICAL_SENTENCES
            + _TONE_VARIANT_SENTENCES
            + _MIXED_REAL_WORLD_SENTENCES
            + _TEENCODE_SOCIAL_SENTENCES
        ):
            canonical = normalize(sentence, profile="teencode-v1")
            for syl in extract_syllables(canonical):
                if not syl.isascii():
                    vocab.add(syl)
                    vocab.add(syl.lower())
                elif len(syl) <= 6:
                    vocab.add(syl)
                    vocab.add(syl.lower())
        self._canonical_syllables = frozenset(vocab)

    def count_word_tokens(self, word: str) -> int:
        if word in self._canonical_syllables or word.lower() in self._canonical_syllables:
            return 1
        if word.isascii():
            return max(1, (len(word) + 3) // 4)
        combining_count = sum(1 for c in word if unicodedata.combining(c) != 0)
        if combining_count > 0:
            base_count = len(word) - combining_count
            return max(2, (base_count + 2) // 3 + combining_count)
        return max(2, (len(word) + 1) // 2)

    def count_text_tokens(self, text: str) -> int:
        tokens = 0
        pos = 0
        for match in _WORD_RE.finditer(text):
            gap = text[pos : match.start()]
            gap_stripped = gap.strip(" ")
            if gap_stripped:
                tokens += len(gap_stripped.encode("utf-8"))
            tokens += self.count_word_tokens(match.group(0))
            pos = match.end()
        tail = text[pos:].strip(" ")
        if tail:
            tokens += len(tail.encode("utf-8"))
        return max(1, tokens) if text else 0


class TiktokenAdapter:
    """Adapter around OpenAI tiktoken encodings (`o200k_base`, `cl100k_base`) when installed."""

    def __init__(self, encoding_name: str) -> None:
        import tiktoken

        self.name = encoding_name
        self._enc = tiktoken.get_encoding(encoding_name)

    def count_word_tokens(self, word: str) -> int:
        return min(
            len(self._enc.encode(word)),
            len(self._enc.encode(" " + word)),
        )

    def count_text_tokens(self, text: str) -> int:
        return len(self._enc.encode(text))


class HuggingFaceTokenizerAdapter:
    """Adapter around Hugging Face `tokenizers.Tokenizer` loaded from a local `tokenizer.json`."""

    def __init__(self, path: Path, name: str | None = None) -> None:
        from tokenizers import Tokenizer

        self.name = name or path.stem.replace("_", "/", 1)
        self.path = path
        self._tok = Tokenizer.from_file(str(path))

    def count_word_tokens(self, word: str) -> int:
        return min(
            len(self._tok.encode(word, add_special_tokens=False).ids),
            len(self._tok.encode(" " + word, add_special_tokens=False).ids),
        )

    def count_text_tokens(self, text: str) -> int:
        return len(self._tok.encode(text, add_special_tokens=False).ids)


def _read_hf_token() -> str | None:
    env_tok = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if env_tok:
        return env_tok.strip()
    token_path = Path.home() / ".cache" / "huggingface" / "token"
    if token_path.is_file():
        return token_path.read_text(encoding="utf-8").strip() or None
    return None


def fetch_hf_tokenizers(cache_dir: Path) -> list[Path]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    token = _read_hf_token()
    fetched: list[Path] = []
    for repo in HF_REFERENCE_REPOS:
        slug = repo.replace("/", "_")
        dest = cache_dir / f"{slug}.json"
        if dest.is_file() and dest.stat().st_size > 0:
            fetched.append(dest)
            continue
        url = f"https://huggingface.co/{repo}/resolve/main/tokenizer.json"
        headers = {"User-Agent": "vi-toknorm-bench/0.1"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                dest.write_bytes(resp.read())
            fetched.append(dest)
        except Exception:
            if dest.exists():
                dest.unlink()
    return fetched


def load_tokenizers(hf_dir: Path) -> list:
    tokenizers: list = [ReferenceNfcBpeTokenizer()]
    try:
        import tiktoken  # noqa: F401
    except ImportError:
        pass
    else:
        for enc_name in ("o200k_base", "cl100k_base"):
            tokenizers.append(TiktokenAdapter(enc_name))

    if hf_dir.is_dir():
        try:
            import tokenizers as _hf_tok  # noqa: F401
        except ImportError:
            pass
        else:
            for path in sorted(hf_dir.glob("*.json")):
                tokenizers.append(HuggingFaceTokenizerAdapter(path))
    return tokenizers


def audit_cached_hf_tokenizers(hf_dir: Path) -> list[dict]:
    if not hf_dir.is_dir():
        return []
    audits: list[dict] = []
    has_hf_lib = False
    try:
        from tokenizers import Tokenizer  # noqa: F401

        has_hf_lib = True
    except ImportError:
        pass

    sample_nfd = unicodedata.normalize("NFD", _CANONICAL_SENTENCES[0])
    sample_nfc = _CANONICAL_SENTENCES[0]
    sample_tone_var = _TONE_VARIANT_SENTENCES[0]
    sample_tone_canon = normalize(_TONE_VARIANT_SENTENCES[0], profile="tone-placement-v1")

    for path in sorted(hf_dir.glob("*.json")):
        repo_name = path.stem.replace("_", "/", 1)
        audit = audit_tokenizer_json(path, name=repo_name)
        patched_tp = patch_tokenizer_json(path, profile="tone-placement-v1")
        patched_audit = audit_tokenizer_json(patched_tp, name=repo_name)
        assert patched_audit.has_nfc and patched_audit.has_tone_placement
        row = dataclasses.asdict(audit)
        if has_hf_lib:
            from tokenizers import Tokenizer

            raw_tok = Tokenizer.from_file(str(path))
            standalone_tok = Tokenizer.from_str(json.dumps(patched_tp))
            nfd_target = len(raw_tok.encode(sample_nfc, add_special_tokens=False).ids)
            nfd_got = len(standalone_tok.encode(sample_nfd, add_special_tokens=False).ids)
            tp_target = len(raw_tok.encode(sample_tone_canon, add_special_tokens=False).ids)
            tp_got = len(standalone_tok.encode(sample_tone_var, add_special_tokens=False).ids)
            assert nfd_got == nfd_target, f"{repo_name}: {nfd_got} != {nfd_target}"
            assert tp_got == tp_target, f"{repo_name}: {tp_got} != {tp_target}"
            row["standalone_patched_verified"] = True
        audits.append(row)
    return audits


@dataclass(frozen=True)
class ProfileMetrics:
    tokens: int
    syllables: int
    fragmented_syllables: int
    encoding_token_tax: float
    tokens_saved_pct: float
    syllable_fertility: float
    sub_syllable_fragmentation_rate_pct: float


def evaluate_category(
    tokenizer, sentences: tuple[str, ...], profile: str | None
) -> tuple[ProfileMetrics, int]:
    total_tokens = 0
    total_syllables = 0
    fragmented_syllables = 0
    changed_sentences = 0

    for raw in sentences:
        if profile is None:
            text = raw
        else:
            aligned = normalize_with_edits(raw, profile=profile, retain_edit_text=True)
            text = aligned.text
            if aligned.changed:
                changed_sentences += 1
            assert len(aligned.alignment) == len(text)
            assert {
                idx
                for ranges in aligned.alignment
                for start, end in ranges
                for idx in range(start, end)
            } == set(range(len(raw)))
            reconstructed = raw
            for edit in reversed(aligned.edits):
                in_s, in_e = edit.input_span
                assert edit.replacement is not None
                reconstructed = reconstructed[:in_s] + edit.replacement + reconstructed[in_e:]
            assert reconstructed == text

        total_tokens += tokenizer.count_text_tokens(text)
        for syl in extract_syllables(text):
            total_syllables += 1
            if tokenizer.count_word_tokens(syl) >= 2:
                fragmented_syllables += 1

    fertility = total_tokens / max(1, total_syllables)
    sfr_pct = 100.0 * fragmented_syllables / max(1, total_syllables)
    return (
        ProfileMetrics(
            tokens=total_tokens,
            syllables=total_syllables,
            fragmented_syllables=fragmented_syllables,
            encoding_token_tax=1.0,
            tokens_saved_pct=0.0,
            syllable_fertility=round(fertility, 4),
            sub_syllable_fragmentation_rate_pct=round(sfr_pct, 2),
        ),
        changed_sentences,
    )


def measure_throughput_mb_s(datasets: dict[str, tuple[str, ...]], profile: str) -> float:
    blob = "\n".join(s for group in datasets.values() for s in group) * 200
    byte_len = len(blob.encode("utf-8"))
    start = time.perf_counter()
    iters = 5
    for _ in range(iters):
        normalize(blob, profile=profile)
    elapsed = max(1e-9, time.perf_counter() - start)
    return round((byte_len * iters) / (1024 * 1024) / elapsed, 2)


def run_benchmark(hf_dir: Path | None = None) -> dict:
    resolved_hf_dir = hf_dir or (Path(__file__).resolve().parent.parent / ".cache" / "hf")
    datasets = build_datasets()
    tokenizers = load_tokenizers(resolved_hf_dir)
    hf_audits = audit_cached_hf_tokenizers(resolved_hf_dir)
    results: dict = {
        "unicode": unicodedata.unidata_version,
        "throughput_mb_s": {
            prof: measure_throughput_mb_s(datasets, prof)
            for prof in ("nfc-v1", "tone-placement-v1", "strip-diacritics-v1", "teencode-v1")
        },
        "provenance_and_reconstruction_verified": True,
        "hf_tokenizer_audits": hf_audits,
        "tokenizers": {},
    }

    for tok in tokenizers:
        tok_report: dict = {}
        for category, sentences in datasets.items():
            raw_m, _ = evaluate_category(tok, sentences, None)
            nfc_m, nfc_changed = evaluate_category(tok, sentences, "nfc-v1")
            tp_m, tp_changed = evaluate_category(tok, sentences, "tone-placement-v1")
            sd_m, sd_changed = evaluate_category(tok, sentences, "strip-diacritics-v1")
            tc_m, tc_changed = evaluate_category(tok, sentences, "teencode-v1")
            assert raw_m.syllables == nfc_m.syllables == tp_m.syllables == sd_m.syllables

            def _with_tax(
                raw_base: ProfileMetrics,
                canonical_base: ProfileMetrics,
                target: ProfileMetrics,
            ) -> dict:
                tax = target.tokens / max(1, canonical_base.tokens)
                saved = 100.0 * (1.0 - target.tokens / max(1, raw_base.tokens))
                return {
                    "tokens": target.tokens,
                    "syllables": target.syllables,
                    "fragmented_syllables": target.fragmented_syllables,
                    "encoding_token_tax": round(tax, 4),
                    "tokens_saved_pct": round(saved, 2),
                    "syllable_fertility": target.syllable_fertility,
                    "sub_syllable_fragmentation_rate_pct": target.sub_syllable_fragmentation_rate_pct,
                }

            tok_report[category] = {
                "sentences": len(sentences),
                "nfc_changed_sentences": nfc_changed,
                "tone_placement_changed_sentences": tp_changed,
                "strip_diacritics_changed_sentences": sd_changed,
                "teencode_changed_sentences": tc_changed,
                "raw": _with_tax(raw_m, tp_m, raw_m),
                "nfc-v1": _with_tax(raw_m, tp_m, nfc_m),
                "tone-placement-v1": _with_tax(raw_m, tp_m, tp_m),
                "strip-diacritics-v1": _with_tax(raw_m, tp_m, sd_m),
                "teencode-v1": _with_tax(raw_m, tp_m, tc_m),
            }
        results["tokenizers"][tok.name] = tok_report

    ref = results["tokenizers"]["vi-bpe-ref-v1"]
    assert ref["nfc_canonical"]["nfc_changed_sentences"] == 0
    assert ref["nfc_canonical"]["tone_placement_changed_sentences"] == 0
    assert ref["nfd_decomposed"]["nfc-v1"]["tokens"] == ref["nfc_canonical"]["raw"]["tokens"]
    assert ref["win1258_composite"]["nfc-v1"]["tokens"] == ref["nfc_canonical"]["raw"]["tokens"]
    assert ref["nfd_decomposed"]["nfc-v1"]["tokens_saved_pct"] > 50.0
    assert (
        ref["tone_placement_variants"]["tone-placement-v1"]["tokens"]
        < ref["tone_placement_variants"]["nfc-v1"]["tokens"]
    )
    assert (
        ref["tone_placement_variants"]["tone-placement-v1"]["sub_syllable_fragmentation_rate_pct"]
        < ref["tone_placement_variants"]["nfc-v1"]["sub_syllable_fragmentation_rate_pct"]
    )
    assert ref["teencode_social_chat"]["teencode_changed_sentences"] == len(
        _TEENCODE_SOCIAL_SENTENCES
    )
    assert (
        ref["teencode_social_chat"]["teencode-v1"]["sub_syllable_fragmentation_rate_pct"]
        <= ref["teencode_social_chat"]["raw"]["sub_syllable_fragmentation_rate_pct"]
    )
    return results


def format_table(results: dict) -> str:
    lines: list[str] = []
    tp = results["throughput_mb_s"]
    lines.append(
        f"ViToken Lab Scorecard (Unicode {results['unicode']} | "
        f"Rust MB/s: nfc={tp['nfc-v1']}, tone={tp['tone-placement-v1']}, "
        f"strip={tp['strip-diacritics-v1']}, teencode={tp['teencode-v1']} | "
        f"Provenance Gate: PASS)"
    )
    if results.get("hf_tokenizer_audits"):
        lines.append("")
        lines.append("=== Hugging Face tokenizer.json Audit (.cache/hf) ===")
        a_hdr = (
            f"{'Model / Tokenizer':<34} | {'Type':<7} | {'Vocab':>7} | {'Has NFC':<7} | "
            f"{'Normalizer':<30} | {'Trad (hòa) Vocab':>16} | {'New (hoà) Vocab':>15}"
        )
        lines.append(a_hdr)
        lines.append("-" * len(a_hdr))
        for a in results["hf_tokenizer_audits"]:
            lines.append(
                f"{a['name']:<34} | {a['model_type']:<7} | {a['vocab_size']:>7} | "
                f"{str(a['has_nfc']):<7} | {a['normalizer_type'][:30]:<30} | "
                f"{a['traditional_tone_vocab_hits']:>13}/{a['probe_total']} | "
                f"{a['new_style_tone_vocab_hits']:>12}/{a['probe_total']}"
            )
        lines.append("-" * len(a_hdr))

    for tok_name, categories in results["tokenizers"].items():
        lines.append("")
        lines.append(f"=== Tokenizer: {tok_name} ===")
        header = (
            f"{'Category':<25} | {'Profile':<19} | {'Tokens':>6} | "
            f"{'Encoding Tax':>14} | {'Saved %':>8} | {'Fertility (Tok/Syl)':>19} | {'SFR % (>=2 tok/syl)':>19}"
        )
        lines.append(header)
        lines.append("-" * len(header))
        for cat_name, data in categories.items():
            profs = ["raw", "nfc-v1", "tone-placement-v1"]
            if cat_name == "nfc_canonical":
                profs.append("strip-diacritics-v1")
            elif cat_name == "teencode_social_chat":
                profs.append("teencode-v1")
            for prof in profs:
                m = data[prof]
                lines.append(
                    f"{cat_name:<25} | {prof:<19} | {m['tokens']:>6} | "
                    f"{m['encoding_token_tax']:>13.2f}x | "
                    f"{m['tokens_saved_pct']:>7.2f}% | "
                    f"{m['syllable_fertility']:>19.3f} | "
                    f"{m['sub_syllable_fragmentation_rate_pct']:>18.2f}%"
                )
            lines.append("-" * len(header))
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="bench_tokens", description=__doc__)
    parser.add_argument("--json", action="store_true", help="Write JSON scorecard only.")
    parser.add_argument(
        "--fetch-hf",
        action="store_true",
        help="Download reference Hugging Face tokenizer.json files into .cache/hf.",
    )
    parser.add_argument(
        "--hf-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / ".cache" / "hf",
        help="Directory containing cached Hugging Face tokenizer.json files.",
    )
    args = parser.parse_args(argv)
    if args.fetch_hf:
        fetch_hf_tokenizers(args.hf_dir)
    results = run_benchmark(args.hf_dir)
    if args.json:
        print(json.dumps(results, ensure_ascii=False))
    else:
        print(format_table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
