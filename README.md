# ViToken Lab — Vietnamese Text Normalization & Token Optimization (Unicode NFC)

![ViToken Lab — Unicode NFC. The character ắ illustrated as base letter a, breve, and acute accent.](assets/vitoken-lab.webp)

**[English](#english) · [Tiếng Việt](#tiếng-việt)**

---

<a id="english"></a>

## English

**ViToken Lab** investigates how to reduce input token counts and sub-syllable fragmentation when processing Vietnamese in Large Language Models (LLMs) while preserving exact textual meaning and character-offset provenance.

Visually identical Vietnamese strings can be encoded using different Unicode code-point sequences (for example, precomposed **NFC** `ắ` vs. decomposed **NFD** `a` + breve `\u0306` + acute `\u0301`, or Windows-1258 composite paste where vowel modifiers are precomposed while tone marks float as combining characters). Most LLM BPE tokenizers are trained on NFC text and shatter decomposed or non-canonical Vietnamese syllables into raw byte/diacritic fragments, inflating token counts by **2.0x–3.8x**.

### Normalization Profiles & Hugging Face Tooling

- **`nfc` / `nfc-v1` (Default)**: Strict Unicode 15.0.0 Normalization Form C (`NFC`) in Rust with a zero-copy `Cow::Borrowed` fast path when input is already NFC. Preserves word choice, casing, whitespace, punctuation, and keeps competing tone-placement conventions (**hòa** vs. **hoà**) distinct.
- **`tone-placement-v1` (Opt-in)**: Runs Unicode 15.0.0 NFC first, then canonicalizes tone-mark placement on well-formed single-tone Vietnamese syllables (`[onset] + [vowel nucleus] + [coda]`, with `qu-` and `gi-` onset disambiguation)—normalizing variants such as **hoà**, **khoẻ**, **thuỷ**, **trừơng**, **qúy**, **gìa** to **hòa**, **khỏe**, **thủy**, **trường**, **quý**, **già** while preserving 100% input code-point provenance (`alignment`).
- **`strip-diacritics-v1` (Opt-in)**: Runs Unicode 15.0.0 NFC first, then deterministically folds all 144 precomposed Vietnamese vowel-tone scalars to plain ASCII base vowels (`ắ` → `a`, `ệ` → `e`, `ự` → `u`) and `đ/Đ` → `d/D` while preserving exact input code-point provenance (useful for search indexing, lexical RAG fallback, and measuring each tokenizer's diacritic token tax).
- **`teencode-v1` (Opt-in)**: Runs `tone-placement-v1` first, then expands unambiguous standalone Vietnamese chat/social shorthand (`ko`/`k`/`hok`/`khum` → `không`, `đc`/`dc` → `được`, `vs` → `với`, `trc` → `trước`, `ng` → `người`, `mk`/`mik` → `mình`, `mn` → `mọi người`, `ntn` → `như thế nào`, `bh` → `bây giờ`, `cx` → `cũng`, `r` → `rồi`, `j` → `gì`, `e` → `em`, etc.) with URL/identifier boundary guards and full multi-character `alignment` tracking.
- **Hugging Face `tokenizer.json` Auditor & Standalone Normalizer Compiler (`vi_toknorm.hf`)**:
  - Audits any Hugging Face `tokenizer.json` for NFC and tone-placement normalizer presence and canonical (`hòa`) vs. new-style (`hoà`) Vietnamese syllable vocabulary coverage (`vi-toknorm --audit-hf-tokenizer path/to/tokenizer.json`).
  - Compiles either `nfc-v1` or `tone-placement-v1` (`NFC` + context-sensitive Vietnamese vowel-cluster `Replace` cascade) directly into a standalone Hugging Face `tokenizer.json` normalizer block so stock Hugging Face `tokenizers` / `transformers` / `vLLM` pipelines normalize NFD and Vietnamese tone placement natively in Rust with zero external Python wrapper (`vi-toknorm --profile tone-placement-v1 --patch-hf-tokenizer tokenizer.json -o tokenizer.vi.json`).

**Choosing a mode.** Keep the default NFC profile for ordinary paste, names, paths, identifiers and quoted text. Select tone placement only when the speaker requests spelling conversion. For a Hugging Face integration, build the default and opt-in tokenizer from separate copies of the original. Offer the choice before encoding. [Side-by-side Vietnamese review](PHAN_HOI.md)

### Local Setup & Build

Requires CPython 3.12, Rust via `rustup`, and `uv` (builds on macOS and Ubuntu; all text passed to `vi-toknorm` is processed locally):

```sh
uv python install 3.12.14
uv venv --python 3.12.14 .venv
rustup toolchain install 1.90.0 --profile minimal
cargo +1.90.0 fetch --locked
uvx --from maturin==1.9.6 maturin build --release --locked --interpreter .venv/bin/python --out dist
uv pip install --offline --no-deps --python .venv/bin/python dist/*.whl
```

Run an example with decomposed **a** + breve + acute (`a\u0306\u0301`):

```sh
.venv/bin/python -c 'import sys; sys.stdout.write("a\u0306\u0301")' | .venv/bin/vi-toknorm --alignment
```

The JSON output contains `"text": "ắ"` and `"alignment": [[[0, 3]]]`, showing that the single output character maps to the half-open input code-point range `[0, 3)`. Omit `--alignment` to output plain normalized UTF-8 text. The CLI validates strict UTF-8 and reports the exact offending byte offset on invalid input.

Examples using the opt-in profiles:

```sh
.venv/bin/python -c 'import sys; sys.stdout.write("hoà bình và sức khoẻ\n")' | .venv/bin/vi-toknorm --profile tone-placement-v1
.venv/bin/python -c 'import sys; sys.stdout.write("Tiếng Việt Đẹp\n")' | .venv/bin/vi-toknorm --profile strip-diacritics-v1
.venv/bin/python -c 'import sys; sys.stdout.write("ok, mai e qua nha, ko trễ\n")' | .venv/bin/vi-toknorm --profile teencode-v1
```

Audit or compile a standalone patched Hugging Face `tokenizer.json` file:

```sh
.venv/bin/vi-toknorm --audit-hf-tokenizer path/to/tokenizer.json
.venv/bin/vi-toknorm --profile tone-placement-v1 --patch-hf-tokenizer path/to/tokenizer.json -o path/to/tokenizer.vi.json
```

### Verification & Token Benchmark

Download the official Unicode 15.0.0 conformance test file (if you agree to the [Unicode License](https://www.unicode.org/license.txt)) and run the verification suite and token benchmark:

```sh
mkdir -p .cache
curl -fsSL https://www.unicode.org/Public/15.0.0/ucd/NormalizationTest.txt -o .cache/NormalizationTest.txt
curl -fsSL https://www.unicode.org/license.txt -o .cache/UNICODE-LICENSE.txt
.venv/bin/python checks/verify.py .cache/NormalizationTest.txt
.venv/bin/python checks/bench_tokens.py
```

To fetch and benchmark real open-weight Hugging Face `tokenizer.json` files alongside OpenAI `tiktoken`:

```sh
.venv/bin/python checks/bench_tokens.py --fetch-hf
uv run --python 3.12.14 --with dist/*.whl --with tiktoken --with tokenizers python checks/bench_tokens.py
```

### Progress & Benchmark Scorecard

#### Milestone Checklist

- [x] **Milestone 1 — Unicode 15.0.0 NFC & Code-Point Provenance (`nfc-v1`)**: Rust + PyO3 core (`src/lib.rs`) with zero-copy fast path for pre-normalized strings, exact input code-point `alignment` tracking across compositions/expansions/reorderings, strict UTF-8 CLI, and 95,370-assertion Unicode 15.0.0 conformance suite.
- [x] **Milestone 2 — Vietnamese Tone-Placement Profile (`tone-placement-v1`), Granular Edit Spans & Token Benchmark (`checks/bench_tokens.py`)**:
  - Added opt-in `--profile tone-placement-v1` in Rust (`src/lib.rs`) canonicalizing Vietnamese syllable tone placement (`hoà` → `hòa`, `khoẻ` → `khỏe`, `thuỷ` → `thủy`, `trừơng` → `trường`, `qúy` → `quý`, `gìa` → `già`) with full provenance preservation even on mixed NFD + displaced-tone inputs.
  - Upgraded `normalize_with_edits()` in Python (`python/vi_toknorm/__init__.py`) to emit minimal per-cluster `Edit` spans derived from the Rust `alignment` partition rather than a single prefix/suffix bounding box.
  - Added `checks/bench_tokens.py` measuring four trackable metrics across 6 Vietnamese input categories:
    1. **Encoding Token Tax ($\tau_{\text{enc}}$)**: Ratio of tokens before vs. after normalization (`1.00x` = zero encoding penalty).
    2. **Tokens Saved (`Saved %`)**: Percentage reduction in input tokens.
    3. **Syllable Fertility ($F_{\text{syl}}$)**: Average tokens per Vietnamese syllable (`1.000` is the 1-token-per-syllable floor).
    4. **Sub-Syllable Fragmentation Rate (`SFR %`)**: Percentage of Vietnamese syllables split into $\ge 2$ sub-tokens.
- [x] **Milestone 3 — Hugging Face `tokenizer.json` Auditor, Standalone Normalizer Compiler & 12-Model Benchmark (`python/vi_toknorm/hf.py`)**:
  - Added `audit_tokenizer_json()` and `patch_tokenizer_json(profile=...)` (plus CLI flags `--audit-hf-tokenizer` and `--patch-hf-tokenizer`) compiling both `nfc-v1` and `tone-placement-v1` into standalone Hugging Face `tokenizer.json` files verified to achieve 100% target token reduction natively inside Hugging Face `tokenizers`.
  - Audited and benchmarked **9 production Hugging Face tokenizers** (`PhoGPT-4B`, `VinaLLaMA-7B`, `Gemma 3`, `Llama 3.1`, `Mistral-Nemo Tekken`, `Qwen 2.5`, `Sailor2`, `DeepSeek-V3`, `BGE-M3`) alongside OpenAI `o200k_base`, `cl100k_base`, and the offline reference `vi-bpe-ref-v1`.
- [x] **Milestone 4 — `strip-diacritics-v1` & `teencode-v1` Profiles + GitHub Actions CI (`.github/workflows/ci.yml`)**:
  - Implemented `--profile strip-diacritics-v1` and `--profile teencode-v1` in Rust (`src/lib.rs`) with full code-point `alignment` and 10,000-case property verification in `checks/verify.py`.
  - Added `.github/workflows/ci.yml` running Rust tests, wheel builds, Unicode 15.0.0 conformance, and token benchmarks across Ubuntu and macOS.

#### Cross-Model Audit & Benchmark Summary (12 Tokenizers)

7 out of 9 audited open-weight Hugging Face `tokenizer.json` files ship **without** an NFC normalizer (including Vietnam's own flagship monolingual models `vinai/PhoGPT-4B` and `vilm/vinallama-7b-chat`), and 8 out of 9 store traditional tone placement (`hòa`: `4/8` to `8/8` in vocab) far more densely than new-style tone placement (`hoà`: `0/8` to `2/8` in vocab):

| Model / Tokenizer | Vocab Size | `tokenizer.json` Has NFC | Trad (`hòa`) in Vocab | New (`hoà`) in Vocab | NFC Fertility ($F_{\text{syl}}$) | NFD Tax ($\tau_{\text{enc}}$) | NFD Saved (`nfc-v1`) | Win-1258 Saved (`nfc-v1`) | Tone-Variant Saved (`tone-placement-v1`) | Tone-Variant `SFR %` (Before → After) |
| :--- | ---: | :---: | :---: | :---: | ---: | ---: | ---: | ---: | ---: | :---: |
| **`vinai/PhoGPT-4B`** *(VN native)* | 20,480 | No (`None`) | **8/8** | 0/8 | **1.069** | **2.75x** | **63.7%** | **35.2%** | **26.6%** | 28.6% → **0.0%** |
| **`vilm/vinallama-7b-chat`** *(VN Llama)* | 46,303 | No (`Prepend+Replace`) | **8/8** | 8/8 | **1.119** | **3.00x** | **66.7%** | **49.9%** | **18.3%** | 18.5% → **1.7%** |
| **`unsloth/gemma-3-4b-it`** *(Gemma 3)* | 262,144 | No (`Replace`) | **8/8** | 2/8 | **1.125** | **2.48x** | **59.6%** | **46.3%** | **23.7%** | 24.4% → **1.7%** |
| **`NousResearch/Meta-Llama-3.1-8B`** | 128,000 | No (`None`) | **7/8** | 1/8 | **1.163** | **2.98x** | **66.5%** | **55.7%** | **23.9%** | 26.1% → **2.5%** |
| **`mistralai/Mistral-Nemo-Base-2407`** | 131,072 | No (`None`) | **4/8** | 0/8 | **1.188** | **3.83x** | **73.9%** | **64.9%** | **21.3%** | 30.2% → **9.2%** |
| **`Qwen/Qwen2.5-7B`** | 151,643 | Yes (`NFC`) | **7/8** | 1/8 | **1.194** | 1.00x | 0.0%* | 0.0%* | **22.9%** | 30.2% → **5.9%** |
| **`sail/Sailor2-8B`** *(SEA LLM)* | 151,643 | Yes (`NFC`) | **7/8** | 1/8 | **1.194** | 1.00x | 0.0%* | 0.0%* | **22.9%** | 30.2% → **5.9%** |
| **`BAAI/bge-m3`** *(Multilingual RAG)* | 250,002 | No (`Precompiled`) | **8/8** | 2/8 | **1.081** | **1.34x** | **25.4%** | **44.5%** | **27.2%** | 24.4% → **0.8%** |
| **`deepseek-ai/DeepSeek-V3`** | 128,000 | No (`Sequence[]`) | 0/8 | 0/8 | 1.956 | **1.91x** | **47.6%** | **36.4%** | **7.1%** | 74.8% → 72.3% |
| **OpenAI `o200k_base`** *(GPT-4o / o-series)* | 200,000 | No | — | — | **1.225** | **2.77x** | **63.8%** | **53.7%** | **21.2%** | 30.2% → **10.9%** |
| **OpenAI `cl100k_base`** *(GPT-4 legacy)* | 100,256 | No | — | — | 2.194 | **1.97x** | **49.3%** | **34.8%** | **6.7%** | 81.5% → 79.8% |
| **`vi-bpe-ref-v1`** *(Offline Reference)* | — | No | **8/8** | 0/8 | **1.069** | **2.67x** | **62.5%** | **50.9%** | **24.9%** | 28.6% → **0.0%** |

*\*Note: `Qwen2.5-7B` and `Sailor2-8B` already embed `{"type": "NFC"}` in their `tokenizer.json` normalizer (handling NFD internally), but still suffer a **30.2% sub-syllable fragmentation rate** on Vietnamese tone-placement variants that `vi-toknorm --profile tone-placement-v1` (or a standalone `tokenizer.json` patched with `--profile tone-placement-v1 --patch-hf-tokenizer`) reduces to **5.9%** (saving **22.9%** of tokens).*

### License

Original code and documentation in this repository are released under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for copyright and third-party dependency notices.

---

<a id="tiếng-việt"></a>

## Tiếng Việt

ViToken Lab tìm hiểu cách giảm số token đầu vào khi xử lý tiếng Việt mà vẫn giữ nguyên nội dung văn bản. Gói mã nguồn này cung cấp công cụ chuẩn hóa Unicode NFC. Hai chuỗi nhìn giống nhau có thể được lưu bằng những dãy ký tự khác nhau. NFC đưa các cách biểu diễn tương đương về cùng một dạng chuẩn. Ví dụ, một chữ **ắ** được nhập dưới dạng **a** kèm dấu trăng và dấu sắc sẽ được chuẩn hóa thành **ắ**.

NFC giữ nguyên cách dùng từ. Hai cách đặt dấu trong **hòa** và **hoà** vẫn khác nhau sau khi chuẩn hóa mặc định (`--profile nfc`). Công cụ cũng giữ chữ hoa, khoảng trắng và dấu câu theo quy tắc NFC. Việc chuẩn hóa có thể ảnh hưởng đến số token tùy bộ tách token và cách nhập văn bản. Gói này dùng để kiểm tra hành vi NFC và đo mức độ phân mảnh âm tiết tiếng Việt. Đánh giá chất lượng đầu ra của mô hình là một bước nghiên cứu riêng.

Nếu bạn chỉ muốn đọc ví dụ và góp ý bằng tiếng Việt, hãy mở [phiếu góp ý](PHAN_HOI.md). Phần dưới dành cho người muốn chạy công cụ.

### Chạy trên máy

Cần CPython 3.12, Rust qua `rustup`, và công cụ `uv`. Mã nguồn có thể được biên dịch trên macOS và Ubuntu. Khi thiết lập lần đầu, các lệnh dưới đây tải công cụ biên dịch và thư viện từ các nguồn tương ứng. Dữ liệu bạn nhập vào lệnh `vi-toknorm` được xử lý trên máy.

Chạy từ thư mục gốc của gói sau khi giải nén:

```sh
uv python install 3.12.14
uv venv --python 3.12.14 .venv
rustup toolchain install 1.90.0 --profile minimal
cargo +1.90.0 fetch --locked
uvx --from maturin==1.9.6 maturin build --release --locked --interpreter .venv/bin/python --out dist
uv pip install --offline --no-deps --python .venv/bin/python dist/*.whl
```

Chạy ví dụ **a** + dấu trăng + dấu sắc:

```sh
.venv/bin/python -c 'import sys; sys.stdout.write("a\u0306\u0301")' | .venv/bin/vi-toknorm --alignment
```

Kết quả JSON có trường `text` là `ắ` và trường `alignment` là `[[[0, 3]]]`. Ký tự đầu ra tương ứng với ba điểm mã Unicode đầu vào tại đoạn từ vị trí 0 đến trước vị trí 3. Bỏ cờ `--alignment` để chỉ lấy văn bản. Lệnh đọc UTF-8 và báo vị trí byte lỗi nếu đầu vào không hợp lệ.

Các cấu hình chuẩn hóa tùy chọn (`--profile`):

```sh
.venv/bin/python -c 'import sys; sys.stdout.write("hoà bình và sức khoẻ\n")' | .venv/bin/vi-toknorm --profile tone-placement-v1
.venv/bin/python -c 'import sys; sys.stdout.write("Tiếng Việt Đẹp\n")' | .venv/bin/vi-toknorm --profile strip-diacritics-v1
.venv/bin/python -c 'import sys; sys.stdout.write("ok, mai e qua nha, ko trễ\n")' | .venv/bin/vi-toknorm --profile teencode-v1
```

Để kiểm tra hoặc biên dịch bộ chuẩn hóa NFC + vị trí dấu thanh trực tiếp vào tệp `tokenizer.json` của Hugging Face:

```sh
.venv/bin/vi-toknorm --audit-hf-tokenizer path/to/tokenizer.json
.venv/bin/vi-toknorm --profile tone-placement-v1 --patch-hf-tokenizer path/to/tokenizer.json -o path/to/tokenizer.vi.json
```

### Tự kiểm tra

Tải bộ kiểm tra chính thức Unicode 15.0.0 nếu bạn đồng ý với điều khoản Unicode, rồi chạy kiểm tra tương thích, ánh xạ vị trí và đo số lượng token tiếng Việt. Tệp dữ liệu kiểm tra được tải riêng và trình kiểm tra xác minh SHA-256 của tệp. [Điều khoản Unicode](https://www.unicode.org/license.txt)

```sh
mkdir -p .cache
curl -fsSL https://www.unicode.org/Public/15.0.0/ucd/NormalizationTest.txt -o .cache/NormalizationTest.txt
curl -fsSL https://www.unicode.org/license.txt -o .cache/UNICODE-LICENSE.txt
.venv/bin/python checks/verify.py .cache/NormalizationTest.txt
.venv/bin/python checks/bench_tokens.py
```

Kết quả kiểm tra dự kiến gồm 19.074 dòng dữ liệu Unicode, 95.370 phép so sánh NFC, 10.000 trường hợp sinh từ một hạt giống cố định (kiểm tra trên cả 4 cấu hình `nfc-v1`, `tone-placement-v1`, `strip-diacritics-v1`, `teencode-v1`) và 60 trường hợp tiếng Việt chọn lọc.

### Tiến độ & Kết quả đo đạc

- [x] **Mốc 1 — Chuẩn hóa Unicode 15.0.0 NFC & Ánh xạ vị trí (`nfc-v1`)**: Lõi Rust + PyO3 (`src/lib.rs`) giữ đường dẫn nhanh không sao chép (`Cow::Borrowed`) khi chuỗi đã ở dạng NFC, truy vết chính xác khoảng điểm mã nguồn (`alignment`) và vượt qua 95.370 phép kiểm tra chính thức của Unicode 15.0.0.
- [x] **Mốc 2 — Chuẩn hóa vị trí dấu thanh (`tone-placement-v1`), Đoạn sửa chi tiết (`edits`) & Đo lường Token (`checks/bench_tokens.py`)**:
  - Bổ sung cấu hình tùy chọn `--profile tone-placement-v1` trong Rust để chuẩn hóa vị trí dấu thanh trên âm tiết tiếng Việt (`hoà` → `hòa`, `khoẻ` → `khỏe`, `thuỷ` → `thủy`, `trừơng` → `trường`, `qúy` → `quý`, `gìa` → `già`) mà vẫn bảo toàn 100% ánh xạ nguồn (`alignment`).
  - Nâng cấp `normalize_with_edits()` trong Python (`python/vi_toknorm/__init__.py`) để xuất danh sách các đoạn sửa tối thiểu (`edits`) tách biệt theo từng cụm ký tự thay đổi.
  - Bổ sung bộ đo kiểm `checks/bench_tokens.py` đo 4 chỉ số: **Hệ số đội token (`Encoding Tax`)**, **Tỷ lệ tiết kiệm token (`Saved %`)**, **Số token trên mỗi âm tiết (`Syllable Fertility`)**, và **Tỷ lệ vỡ âm tiết (`SFR %`)**.
- [x] **Mốc 3 — Kiểm toán & Biên dịch bộ chuẩn hóa độc lập vào `tokenizer.json` Hugging Face (`python/vi_toknorm/hf.py`) và Đo kiểm 12 Bộ tách Token**:
  - Bổ sung `audit_tokenizer_json()` và `patch_tokenizer_json(profile=...)` (cùng cờ CLI `--audit-hf-tokenizer`, `--patch-hf-tokenizer`) để nhúng cả `nfc-v1` và `tone-placement-v1` trực tiếp vào tệp `tokenizer.json`.
  - Thực nghiệm trên 9 bộ tách token mã nguồn mở lớn (`PhoGPT-4B`, `VinaLLaMA-7B`, `Gemma 3`, `Llama 3.1`, `Mistral-Nemo Tekken`, `Qwen 2.5`, `Sailor2`, `DeepSeek-V3`, `BGE-M3`) cùng `o200k_base` và `cl100k_base` của OpenAI (xem bảng tổng hợp ở phần tiếng Anh phía trên).
- [x] **Mốc 4 — Bổ sung `strip-diacritics-v1`, `teencode-v1` & Tích hợp GitHub Actions CI (`.github/workflows/ci.yml`)**:
  - Hoàn thiện `--profile strip-diacritics-v1` (lược bỏ dấu tiếng Việt về chữ cái ASCII kèm ánh xạ vị trí) và `--profile teencode-v1` (chuẩn hóa từ viết tắt chat tiếng Việt không nhập nhằng kèm bảo vệ URL/định danh).
  - Thiết lập quy trình kiểm thử tự động `.github/workflows/ci.yml` trên Ubuntu và macOS.

Xem thêm [thông báo về mã và dữ liệu bên thứ ba](THIRD_PARTY_NOTICES.md).

### Giấy phép

Mã nguồn và tài liệu gốc trong kho này được phát hành theo [Apache License 2.0](LICENSE), cho phép dùng trong sản phẩm thương mại. Xem [NOTICE](NOTICE) để biết thông tin bản quyền.

<!-- input-v1 results -->
## Benchmark history · Tiến độ qua từng lần đo

Each dot is one measured revision. A point is earned when the complete sequence of token IDs matches the target. The same 38 Vietnamese inputs run through PhoGPT-4B and Qwen2.5-7B, for 76 checks. The user explicitly requests tone conversion on six inputs. All other inputs use NFC. This small development suite measures input fidelity. Model answers and speaker preferences require separate evaluation.

Mỗi chấm là một lần đo trên cùng 38 câu với hai bộ tách token. Chỉ khi người dùng chủ động yêu cầu, công cụ mới đổi vị trí dấu thanh. Bảng ghi ngày **chạy phép đo** theo UTC. M3 và M4 được đo lại từ các phiên bản đã lưu.

![Exact token-ID matches over dated revisions. The table below gives every plotted value.](benchmarks/input-v1/progress.svg)

| Measured (UTC) | Revision | What changed | ViToken Lab | Underthesea | ftfy | 76 checks per tool |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 2026-11-29 | [M3](https://github.com/corgi-verse/vitoken-lab-nfc/commit/af80eee22e1e6268a93dbb90df9f7b67557cbcbc) | Added the standalone NFC compiler. | 64 | 74 | 64 | [Results](benchmarks/input-v1/runs/2026-11-29-m3.json) |
| 2026-11-29 | [M4](https://github.com/corgi-verse/vitoken-lab-nfc/commit/ff31135cc9446574e1272abc890e8c938b410e2e) | Added opt-in Vietnamese tone placement. | 74 | 74 | 64 | [Results](benchmarks/input-v1/runs/2026-11-29-m4.json) |
| 2026-11-29 | [M5](https://github.com/corgi-verse/vitoken-lab-nfc/commit/a78bf480668aac4e4b14d3e1c7cf26b46d9ff667) | Handled uppercase conversion and added a speaker review. | 76 | 74 | 64 | [Results](benchmarks/input-v1/runs/2026-11-29-m5.json) |

[Benchmark method, pinned versions and instructions for the next pass](benchmarks/input-v1/README.md) · [Phiếu góp ý tiếng Việt](PHAN_HOI.md)
