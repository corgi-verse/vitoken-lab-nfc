# ViToken Lab — Vietnamese Text Normalization & Token Optimization (Unicode NFC)

![ViToken Lab — Unicode NFC. The character ắ illustrated as base letter a, breve, and acute accent.](assets/vitoken-lab.webp)

**[English](#english) · [Tiếng Việt](#tiếng-việt)**

---

<a id="english"></a>

## English

**ViToken Lab** investigates how to reduce input token counts when processing Vietnamese in Large Language Models (LLMs) while preserving exact textual meaning and character-offset provenance.

Visually identical Vietnamese strings can be encoded using different Unicode code-point sequences (for example, precomposed **NFC** `ắ` vs. decomposed **NFD** `a` + breve `\u0306` + acute `\u0301`, or Windows-1258 composite paste where vowel modifiers are precomposed while tone marks float as combining characters). Most LLM BPE tokenizers are trained on NFC text and shatter decomposed or non-canonical Vietnamese syllables into raw byte/diacritic fragments, inflating token counts by **2.0x–2.8x**.

### Profiles

- **`nfc` / `nfc-v1` (Default)**: Strict Unicode 15.0.0 Normalization Form C (`NFC`) in Rust with a zero-copy `Cow::Borrowed` fast path when input is already NFC. Preserves word choice, casing, whitespace, punctuation, and keeps competing tone-placement conventions (**hòa** vs. **hoà**) distinct.
- **`tone-placement-v1` (Opt-in)**: Runs Unicode 15.0.0 NFC first, then canonicalizes tone-mark placement on well-formed single-tone Vietnamese syllables (`[onset] + [vowel nucleus] + [coda]`, with `qu-` and `gi-` onset disambiguation)—normalizing variants such as **hoà**, **khoẻ**, **thuỷ**, **trừơng**, **qúy**, **gìa** to **hòa**, **khỏe**, **thủy**, **trường**, **quý**, **già** while preserving 100% input code-point provenance (`alignment`).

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

To also canonicalize Vietnamese syllable tone placement, pass `--profile tone-placement-v1`:

```sh
.venv/bin/python -c 'import sys; sys.stdout.write("hoà bình và sức khoẻ\n")' | .venv/bin/vi-toknorm --profile tone-placement-v1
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

`checks/verify.py` verifies the SHA-256 of `NormalizationTest.txt` and runs **19,074** official Unicode conformance rows (**95,370** NFC assertions), **10,000** seeded property tests (verifying idempotence, exact input code-point partition coverage, and forward/backward multi-span `Edit` reconstruction across both `nfc-v1` and `tone-placement-v1`), **50** curated Vietnamese and Unicode edge cases, and **4** invalid UTF-8 rejection tests.

### Progress & Benchmark Scorecard

#### Milestone Checklist

- [x] **Milestone 1 — Unicode 15.0.0 NFC & Code-Point Provenance (`nfc-v1`)**: Rust + PyO3 core (`src/lib.rs`) with zero-copy fast path for pre-normalized strings, exact input code-point `alignment` tracking across compositions/expansions/reorderings, strict UTF-8 CLI, and 95,370-assertion Unicode 15.0.0 conformance suite.
- [x] **Milestone 2 — Vietnamese Tone-Placement Profile (`tone-placement-v1`), Granular Edit Spans & Token Benchmark (`checks/bench_tokens.py`)**:
  - Added opt-in `--profile tone-placement-v1` in Rust (`src/lib.rs`) canonicalizing Vietnamese syllable tone placement (`hoà` → `hòa`, `khoẻ` → `khỏe`, `thuỷ` → `thủy`, `trừơng` → `trường`, `qúy` → `quý`, `gìa` → `già`) with full provenance preservation even on mixed NFD + displaced-tone inputs.
  - Upgraded `normalize_with_edits()` in Python (`python/vi_toknorm/__init__.py`) to emit minimal per-cluster `Edit` spans derived from the Rust `alignment` partition rather than a single prefix/suffix bounding box.
  - Added `checks/bench_tokens.py` measuring four trackable metrics across 5 Vietnamese input categories (offline reference tokenizer `vi-bpe-ref-v1`, plus OpenAI `o200k_base` and `cl100k_base` when `tiktoken` is present):
    1. **Encoding Token Tax ($\tau_{\text{enc}}$)**: Ratio of tokens before vs. after normalization (`1.00x` = zero encoding penalty).
    2. **Tokens Saved (`Saved %`)**: Percentage reduction in input tokens.
    3. **Syllable Fertility ($F_{\text{syl}}$)**: Average tokens per Vietnamese syllable (`1.000` is the 1-token-per-syllable floor).
    4. **Sub-Syllable Fragmentation Rate (`SFR %`)**: Percentage of Vietnamese syllables split into $\ge 2$ sub-tokens.
- [ ] **Upcoming Milestones**: `strip-diacritics-v1`, `teencode-v1`, and a direct Hugging Face `tokenizers` normalizer integration.

#### Measured Benchmark Scorecard (`checks/bench_tokens.py`)

Rust normalization throughput measured at **~89–92 MB/s** (`nfc-v1`) and **~37–38 MB/s** (`tone-placement-v1`) on Apple Silicon (`100%` provenance partition & edit-reconstruction gate passing):

| Category | Profile | `o200k_base` Tokens | Encoding Tax ($\tau_{\text{enc}}$) | `o200k_base` Saved | Syllable Fertility ($F_{\text{syl}}$) | Sub-Syllable Frag (`SFR %`) | Offline Ref (`vi-bpe-ref-v1`) Saved |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`nfc_canonical`** *(160 syllables, control)* | `raw` / `nfc-v1` / `tone-placement-v1` | 196 | **1.00x** | 0.00% | 1.225 | 13.12% | 0.00% (171 → 171) |
| **`nfd_decomposed`** *(160 syllables, macOS/PDF NFD)* | `raw` | 542 | **2.77x** | 0.00% | 3.388 | 86.88% | 0.00% (456 tokens) |
| | `nfc-v1` | 196 | **1.00x** | **63.84%** | **1.225** | **13.12%** | **62.50%** (456 → 171) |
| **`win1258_composite`** *(160 syllables, floating tones)* | `raw` | 423 | **2.16x** | 0.00% | 2.644 | 73.12% | 0.00% (348 tokens) |
| | `nfc-v1` | 196 | **1.00x** | **53.66%** | **1.225** | **13.12%** | **50.86%** (348 → 171) |
| **`tone_placement_variants`** *(119 syllables, already NFC)* | `raw` / `nfc-v1` | 184 | **1.27x** | 0.00% | 1.546 | 31.09% | 0.00% (173 tokens) |
| | `tone-placement-v1` | 145 | **1.00x** | **21.20%** | **1.218** | **11.76%** | **24.86%** (173 → 130) |
| **`mixed_real_world`** *(88 syllables, chat/URL/emoji)* | `raw` | 142 | **1.18x** | 0.00% | 1.614 | 28.41% | 0.00% (138 tokens) |
| | `nfc-v1` | 127 | **1.06x** | 10.56% | 1.443 | 22.73% | 9.42% (138 → 125) |
| | `tone-placement-v1` | 120 | **1.00x** | **15.49%** | **1.364** | **15.91%** | **15.22%** (138 → 117) |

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

Nếu muốn chuẩn hóa thêm vị trí dấu thanh trên âm tiết tiếng Việt (ví dụ đưa **hoà**, **khoẻ**, **thuỷ**, **trừơng**, **qúy** về **hòa**, **khỏe**, **thủy**, **trường**, **quý** sau bước NFC), dùng cấu hình tùy chọn `--profile tone-placement-v1`:

```sh
.venv/bin/python -c 'import sys; sys.stdout.write("hoà bình và sức khoẻ\n")' | .venv/bin/vi-toknorm --profile tone-placement-v1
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

Kết quả kiểm tra dự kiến gồm 19.074 dòng dữ liệu Unicode, 95.370 phép so sánh NFC, 10.000 trường hợp sinh từ một hạt giống cố định và 50 trường hợp tiếng Việt chọn lọc.

### Tiến độ & Kết quả đo đạc

- [x] **Mốc 1 — Chuẩn hóa Unicode 15.0.0 NFC & Ánh xạ vị trí (`nfc-v1`)**: Lõi Rust + PyO3 (`src/lib.rs`) giữ đường dẫn nhanh không sao chép (`Cow::Borrowed`) khi chuỗi đã ở dạng NFC, truy vết chính xác khoảng điểm mã nguồn (`alignment`) và vượt qua 95.370 phép kiểm tra chính thức của Unicode 15.0.0.
- [x] **Mốc 2 — Chuẩn hóa vị trí dấu thanh (`tone-placement-v1`), Đoạn sửa chi tiết (`edits`) & Đo lường Token (`checks/bench_tokens.py`)**:
  - Bổ sung cấu hình tùy chọn `--profile tone-placement-v1` trong Rust để chuẩn hóa vị trí dấu thanh trên âm tiết tiếng Việt (`hoà` → `hòa`, `khoẻ` → `khỏe`, `thuỷ` → `thủy`, `trừơng` → `trường`, `qúy` → `quý`, `gìa` → `già`) mà vẫn bảo toàn 100% ánh xạ nguồn (`alignment`).
  - Nâng cấp `normalize_with_edits()` trong Python (`python/vi_toknorm/__init__.py`) để xuất danh sách các đoạn sửa tối thiểu (`edits`) tách biệt theo từng cụm ký tự thay đổi.
  - Bổ sung bộ đo kiểm `checks/bench_tokens.py` đo 4 chỉ số: **Hệ số đội token (`Encoding Tax`)**, **Tỷ lệ tiết kiệm token (`Saved %`)**, **Số token trên mỗi âm tiết (`Syllable Fertility`)**, và **Tỷ lệ vỡ âm tiết (`SFR %`)**.
- [ ] **Mốc tiếp theo**: `strip-diacritics-v1`, `teencode-v1`, và tích hợp trực tiếp với bộ tách token Hugging Face `tokenizers`.

Xem thêm [thông báo về mã và dữ liệu bên thứ ba](THIRD_PARTY_NOTICES.md).

### Giấy phép

Mã nguồn và tài liệu gốc trong kho này được phát hành theo [Apache License 2.0](LICENSE), cho phép dùng trong sản phẩm thương mại. Xem [NOTICE](NOTICE) để biết thông tin bản quyền.
