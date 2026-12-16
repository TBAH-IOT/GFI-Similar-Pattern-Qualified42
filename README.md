# GFI Similar Pattern · 42 coin × 3 khung

**42 coin có kết quả riêng trên cả 15m, 1h và 4h, đủ 126 cặp.** Khi đổi coin, giao diện giữ khung bạn đang xem và vẽ mẫu thuộc đúng coin, đúng khung. Gạch vàng đánh dấu mẫu đang mở, gạch xám đánh dấu mẫu lịch sử đã đóng. Khung 1D chỉ có giá.

## Chạy bản 42 coin

```sh
python -m pip install -r requirements-lock.txt
python tools/audit_coverage.py --check
python demo_server.py --port 8767 --open
```

Trên Windows, sau khi cài thư viện, có thể mở **START_TOP42.cmd**. Thử [BTC 15m](http://127.0.0.1:8767/?symbol=BTCUSDT&tf=15m), [BTC 1h](http://127.0.0.1:8767/?symbol=BTCUSDT&tf=1h), [BTC 4h](http://127.0.0.1:8767/?symbol=BTCUSDT&tf=4h). Chạy `python server.py --port 8765 --open` để xem dữ liệu Binance trực tiếp.

## Kết quả quét lúc 12 giờ 26 ngày 16/12/2026, giờ Việt Nam

**126/126 cặp có kết quả hiển thị, gồm 118 mẫu tham khảo đang mở và 8 pattern đã được nhận diện trong lịch sử, hiện đã đóng.** Kết quả có thể đổi sau mỗi nến đóng.

| Khung | Cặp có kết quả | Mẫu tham khảo đang mở | Pattern lịch sử đã đóng |
|---|---:|---:|---:|
| 15m | 42/42 | 42 | 0 |
| 1h | 42/42 | 38 | 4 |
| 4h | 42/42 | 38 | 4 |
| Tổng | **126/126** | **118** | **8** |

Tám cặp dùng pattern lịch sử là EDEN 1h, LTC 1h, ARK 1h và 4h, FRAX 1h và 4h, CFG 4h, AT 4h. Cả 126 cặp đều có pattern qua ngưỡng nhận diện từ 85% trở lên. Snapshot không cần dùng nearest shape. Giao diện ghi rõ tám mẫu lịch sử đã đóng.

[Kết quả từng cặp](demo-data/liquid/coverage.json) · [Xếp hạng khối lượng](demo-data/liquid/ranking.json) · [Đối chiếu 10 câu hỏi audit](docs/DETECTION-AUDIT-VI.md) · [Tích hợp API](docs/INTEGRATION-VI.md)

Chọn 42 cặp USDT đang giao dịch trên Binance Spot theo [khối lượng quy đổi 24 giờ](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints) giảm dần, loại stablecoin, tiền pháp định, sản phẩm cổ phiếu, quỹ và vàng theo danh sách khai báo trong file xếp hạng. Mỗi coin có tối đa 1.000 nến đóng mỗi khung intraday và 100 nến ngày. Cập nhật dữ liệu bằng `python tools/refresh_liquid.py --count 42`, rồi tạo lại báo cáo và checksum trước khi đóng gói.

**Giới hạn kiểm định.** Cả 126 lựa chọn trong snapshot là `reference_only`, có `actionable=false` và `prediction=null`. Coverage này không đo số cấu hình đạt OOS. Chưa có kiểm định OOS riêng cho 39 coin ngoài BTC, NEAR và SOL. Mẫu phát hiện thật có thể hết hạn hoặc chạm biên sau nến mới. Khi dữ liệu lỗi, phẳng hoặc chưa đủ, API báo thiếu dữ liệu.

## Bộ V41 gốc và chế độ tương thích

Source, model, dữ liệu đã quét và giao diện tham chiếu để tích hợp Similar Pattern vào web tổng. **V41 mặc định chỉ vẽ hai mũi tên kịch bản tăng/giảm** trên biểu đồ nến thật; không hiển thị nến dự báo mờ hay nút CANDLE. Độ đậm của hướng chính tăng liên tục theo accuracy của cấu hình. Bản này ghép từ gói V2 đã chuẩn hóa hash model và source giao diện V41 local.

### Xem lại dữ liệu V41 trong 3 bước

1. Giải nén toàn bộ ZIP, mở terminal **ngay trong thư mục chứa file này**.
2. Chạy `python tools/preflight.py` và `python tools/verify_bundle.py` để kiểm tra file và SHA256.
3. Cài `python -m pip install -r requirements-lock.txt`, rồi xem demo offline: `python demo_server.py --port 8767`, mở `http://127.0.0.1:8767/?v=41&symbol=BTCUSDT&tf=1h`.

Chế độ mặc định và `--liquid` dùng snapshot đồng bộ 42 coin. Dùng `--legacy` để xem snapshot V41 gốc của BTC, NEAR và SOL. Mốc thời gian của hai bộ khác nhau. Dữ liệu demo luôn là ảnh chụp lịch sử.

## Chạy service realtime tham chiếu

Python 3.13 đã dùng khi kiểm tra gói. Tạo môi trường ảo rồi cài dependencies:

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python tools/preflight.py --runtime
python tools/model_identity.py --check-registry
python server.py --host 127.0.0.1 --port 8765
```

Mở `http://127.0.0.1:8765/?v=41&embed=1&symbol=BTCUSDT&tf=1h`. Service cần truy cập Binance Spot public REST; trình duyệt có WebSocket và REST dự phòng. Scanner xử lý theo **nến đóng**, không tạo pattern mới ở mỗi tick. Lúc khởi động, pattern snapshot có `bootstrap_snapshot=true`, `actionable=false` cho đến khi worker và nguồn live sẵn sàng. UI phải hiển thị đúng trạng thái snapshot/stale; không coi cache là realtime.

`server.py` là service demo tham chiếu. Khi đưa vào web tổng, đặt sau gateway HTTPS/auth và chạy worker dưới giám sát process; chưa có kiểm thử tải production. `demo_server.py` chỉ để QA offline.

## Tích hợp vào web tổng

- Nhanh nhất: nhúng iframe cùng origin với `?v=41&embed=1&symbol=BTCUSDT&tf=1h`. Parent cập nhật `symbol` và `tf` khi người dùng đổi coin/khung. Xem [hướng dẫn tích hợp](docs/INTEGRATION-VI.md).
- API V41 dùng `GET /api/market?symbol=BTCUSDT&tf=1h&view=v40` và `/api/patterns` với cùng query. `view=v40` là tên contract trả đường OHLC lịch sử đại diện và N theo từng occurrence; **không có nghĩa giao diện đang dùng V40**.
- `static/integration/similar-pattern-adapter.js` là adapter cũ cho Lightweight Charts 5 và V34. Nếu ghép trực tiếp thay vì iframe, cần port lớp mũi tên ở `static/forecast-arrows.js` và kiểm tra lại hành vi V41; adapter cũ không tự cho giao diện V41.

BTC dùng baseline đã chốt; NEAR/SOL dùng registry riêng. Hash template/registry đã chuẩn hóa trong `engine/canonical_catalog.py` và `engine/canonical_price_catalog.json`; không cần compatibility shim 1 ULP. Gói có 12 snapshot (3 coin × 4 khung), 12 file history, 9 forecast path libraries, 279 cấu trúc hiển thị đã gom Entry trùng. Snapshot mỗi nhánh có 10 OHLC nguồn; V41 có thể kéo dài N theo occurrence khi nguồn đủ. `demo-data/manifest.json` ghi thời điểm snapshot; dữ liệu snapshot không cập nhật tự động.

Các chỉ số khác nhau: **similarity** đo hình dạng, **configured win rate** là TP trước SL trong kiểm định, còn **xác suất tăng/giảm** là thống kê hướng. Mũi tên là cách hiển thị hai kịch bản từ đường lịch sử, không phải cam kết giá sẽ đi theo nét vẽ. Xem [logic model](docs/MODEL-LOGIC-VI.md), [hiển thị V41](docs/V41-DISPLAY-VI.md), [mở rộng coin](docs/SCALING-VI.md) và [nghiệm thu](docs/ACCEPTANCE.md).

## Đưa lên GitHub

Giải nén rồi commit **nội dung thư mục** này bằng Git CLI/GitHub Desktop. ZIP bàn giao lớn hơn 100 MB nên dùng nó làm tệp chuyển giao, không commit nguyên ZIP vào repository. File lớn nhất trong nội dung gói dưới 100 MB; một số file lớn hơn mức upload qua trình duyệt GitHub (25 MiB/file). `.gitignore` chỉ loại output phát sinh, môi trường ảo và bí mật; dữ liệu `demo-data/`, `runtime/history/`, `runtime/*-forecast-paths.json.gz` là phần bàn giao bắt buộc. Không tự bỏ chúng khi upload.

`.gitattributes` giữ nguyên byte của mọi file qua Git checkout để `SHA256SUMS.json` còn khớp trên máy khác, kể cả Windows tự động đổi LF/CRLF.

Nếu tạo **repository mới**, mở terminal trong thư mục vừa giải nén (nơi có `README.md`) rồi chạy `git init -b main` **trước** `git add .`. Trên một số máy, thư mục cha đã là Git repo; kiểm tra `git rev-parse --show-toplevel` phải trỏ đúng thư mục gói. Nếu đưa vào **repository công ty đang có**, chép nội dung gói vào vị trí Dustin chọn và chạy `git status` tại đúng repository đó trước khi commit. Không chạy `git add .` từ thư mục cha chứa các file cá nhân.

`VALIDATION.json` ghi kiểm tra đã chạy trên gói này. `SHA256SUMS.json` bảo vệ từng file. `Dockerfile` và `compose.yaml` được cung cấp làm cấu hình tham khảo; cần kiểm tra riêng trong hạ tầng công ty.
