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

Kết quả kiểm tra dự kiến gồm 19.074 dòng dữ liệu Unicode, 95.370 phép so sánh NFC và 10.000 trường hợp sinh từ một hạt giống cố định.

Xem thêm [thông báo về mã và dữ liệu bên thứ ba](THIRD_PARTY_NOTICES.md).

## Giấy phép

Mã nguồn và tài liệu gốc trong kho này được phát hành theo [Apache License 2.0](LICENSE), cho phép dùng trong sản phẩm thương mại. Xem [NOTICE](NOTICE) để biết thông tin bản quyền.
