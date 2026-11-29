# ViToken Lab — Chuẩn hóa tiếng Việt (Unicode NFC)

![ViToken Lab — Unicode NFC. Chữ ắ được minh họa bằng chữ a, dấu trăng và dấu sắc.](assets/vitoken-lab.webp)

ViToken Lab tìm hiểu cách giảm số token đầu vào khi xử lý tiếng Việt mà vẫn giữ nguyên nội dung văn bản. Gói mã nguồn này cung cấp công cụ chuẩn hóa Unicode NFC. Hai chuỗi nhìn giống nhau có thể được lưu bằng những dãy ký tự khác nhau. NFC đưa các cách biểu diễn tương đương về cùng một dạng chuẩn. Ví dụ, một chữ **ắ** được nhập dưới dạng **a** kèm dấu trăng và dấu sắc sẽ được chuẩn hóa thành **ắ**.

NFC giữ nguyên cách dùng từ. Hai cách đặt dấu trong **hòa** và **hoà** vẫn khác nhau sau khi chuẩn hóa. Công cụ cũng giữ chữ hoa, khoảng trắng và dấu câu theo quy tắc NFC. Việc chuẩn hóa có thể ảnh hưởng đến số token tùy bộ tách token và cách nhập văn bản. Gói này dùng để kiểm tra hành vi NFC. Đánh giá chất lượng đầu ra của mô hình là một bước nghiên cứu riêng.

Nếu bạn chỉ muốn đọc ví dụ và góp ý bằng tiếng Việt, hãy mở [phiếu góp ý](PHAN_HOI.md). Phần dưới dành cho người muốn chạy công cụ.

## Chạy trên máy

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

## Tự kiểm tra

Tải bộ kiểm tra chính thức Unicode 15.0.0 nếu bạn đồng ý với điều khoản Unicode, rồi chạy kiểm tra tương thích, ánh xạ vị trí và đo số lượng token tiếng Việt. Tệp dữ liệu kiểm tra được tải riêng và trình kiểm tra xác minh SHA-256 của tệp. [Điều khoản Unicode](https://www.unicode.org/license.txt)

```sh
mkdir -p .cache
curl -fsSL https://www.unicode.org/Public/15.0.0/ucd/NormalizationTest.txt -o .cache/NormalizationTest.txt
curl -fsSL https://www.unicode.org/license.txt -o .cache/UNICODE-LICENSE.txt
.venv/bin/python checks/verify.py .cache/NormalizationTest.txt
.venv/bin/python checks/bench_tokens.py
```

Kết quả kiểm tra dự kiến gồm 19.074 dòng dữ liệu Unicode, 95.370 phép so sánh NFC, 10.000 trường hợp sinh từ một hạt giống cố định và 50 trường hợp tiếng Việt chọn lọc.

## Tiến độ & Kết quả đo đạc (Progress & Benchmark Scorecard)

### Các hạng mục đã hoàn thành (Completed Milestones)

- [x] **Mốc 1 — Chuẩn hóa Unicode 15.0.0 NFC & Ánh xạ vị trí (`nfc-v1`)**: Lõi Rust + PyO3 (`src/lib.rs`) giữ đường dẫn nhanh không sao chép (`Cow::Borrowed`) khi chuỗi đã ở dạng NFC, truy vết chính xác khoảng điểm mã nguồn (`alignment`) và vượt qua 95.370 phép kiểm tra chính thức của Unicode 15.0.0.
- [x] **Mốc 2 — Chuẩn hóa vị trí dấu thanh (`tone-placement-v1`) & Đo lường Token (`checks/bench_tokens.py`)**:
  - Bổ sung cấu hình tùy chọn `--profile tone-placement-v1` trong Rust để chuẩn hóa vị trí dấu thanh trên âm tiết tiếng Việt (`hoà` → `hòa`, `khoẻ` → `khỏe`, `thuỷ` → `thủy`, `trừơng` → `trường`, `qúy` → `quý`, `gìa` → `già`) mà vẫn bảo toàn 100% ánh xạ nguồn (`alignment`), bao gồm cả văn bản đầu vào trộn lẫn NFD và sai vị trí dấu.
  - Nâng cấp `normalize_with_edits()` trong Python (`python/vi_toknorm/__init__.py`) để xuất danh sách các đoạn sửa tối thiểu (`edits`) tách biệt theo từng cụm ký tự thay đổi thay vì gộp chung một khung bao toàn chuỗi.
  - Bổ sung bộ đo kiểm `checks/bench_tokens.py` theo dõi 4 chỉ số: **Hệ số đội token (`Encoding Tax`)**, **Tỷ lệ tiết kiệm token (`Saved %`)**, **Số token trên mỗi âm tiết (`Syllable Fertility`)**, và **Tỷ lệ vỡ âm tiết (`Sub-Syllable Fragmentation Rate - SFR %`)**.
- [ ] **Mốc tiếp theo (Planned Profiles)**: `strip-diacritics-v1`, `teencode-v1`, và cầu nối trực tiếp cho bộ tách token Hugging Face `tokenizers`.

### Bảng điểm đo kiểm (`checks/bench_tokens.py`)

Kết quả đo trên bộ ngữ liệu kiểm thử tiếng Việt (so sánh bộ tách token tham chiếu ngoại tuyến `vi-bpe-ref-v1` và `o200k_base` của OpenAI khi cài `tiktoken`):

| Nhóm dữ liệu (Category) | Cấu hình (`Profile`) | Token (`o200k_base`) | Hệ số đội (`Encoding Tax`) | Tiết kiệm (`o200k_base`) | Token / Âm tiết (`Fertility`) | Vỡ âm tiết (`SFR %`) | Tiết kiệm (`vi-bpe-ref-v1`) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`nfc_canonical`** *(160 âm tiết, nhóm đối chứng)* | `raw` / `nfc-v1` / `tone-placement-v1` | 196 | **1.00x** | 0.00% | 1.225 | 13.12% | 0.00% (171 → 171) |
| **`nfd_decomposed`** *(160 âm tiết, NFD macOS/PDF)* | `raw` | 542 | **2.77x** | 0.00% | 3.388 | 86.88% | 0.00% (456 token) |
| | `nfc-v1` | 196 | **1.00x** | **63.84%** | **1.225** | **13.12%** | **62.50%** (456 → 171) |
| **`win1258_composite`** *(160 âm tiết, dấu rời Windows-1258)* | `raw` | 423 | **2.16x** | 0.00% | 2.644 | 73.12% | 0.00% (348 token) |
| | `nfc-v1` | 196 | **1.00x** | **53.66%** | **1.225** | **13.12%** | **50.86%** (348 → 171) |
| **`tone_placement_variants`** *(119 âm tiết, đã ở NFC)* | `raw` / `nfc-v1` | 184 | **1.27x** | 0.00% | 1.546 | 31.09% | 0.00% (173 token) |
| | `tone-placement-v1` | 145 | **1.00x** | **21.20%** | **1.218** | **11.76%** | **24.86%** (173 → 130) |
| **`mixed_real_world`** *(88 âm tiết, chat/URL/emoji)* | `raw` | 142 | **1.18x** | 0.00% | 1.614 | 28.41% | 0.00% (138 token) |
| | `nfc-v1` | 127 | **1.06x** | 10.56% | 1.443 | 22.73% | 9.42% (138 → 125) |
| | `tone-placement-v1` | 120 | **1.00x** | **15.49%** | **1.364** | **15.91%** | **15.22%** (138 → 117) |

Xem thêm [thông báo về mã và dữ liệu bên thứ ba](THIRD_PARTY_NOTICES.md).

## Giấy phép

Mã nguồn và tài liệu gốc trong kho này được phát hành theo [Apache License 2.0](LICENSE), cho phép dùng trong sản phẩm thương mại. Xem [NOTICE](NOTICE) để biết thông tin bản quyền.
