# Tích hợp V41 vào web tổng

**42 coin được xét độc lập trên cả ba khung 15m, 1h và 4h.** Lấy danh sách từ `GET /api/assets`. Dùng `GET /api/market?symbol=ETHUSDT&tf=15m&view=v40`, rồi đổi `tf` sang `1h` hoặc `4h` để lấy mẫu riêng. Khi đổi coin, giao diện giữ khung đang xem. URL thiếu `tf` mặc định là `1h`.

`GET /api/coverage?symbol=ETHUSDT` trả `expected_pairs=3`, số cặp có kết quả, số cặp đã nhận diện pattern, số mẫu còn mở và object `frames` chứa ba bản ghi riêng. Phản hồi market và patterns có `coverage` cho khung yêu cầu và `coverage_by_timeframe` cho cả ba khung. Dùng `coverage.id` để chọn phần tử trong `signals`. `coverage.timeframe` phải trùng `timeframe` của phản hồi. Khung 1d không tham gia chọn mẫu.

Mỗi khung ưu tiên pattern gốc đang mở có thể kích hoạt, rồi đến pattern tham khảo đang mở của pipeline. Loại mẫu lịch sử dựng lại, bootstrap và mẫu đã đóng khỏi lựa chọn ưu tiên. Các kết quả gốc vẫn được giữ trong danh sách.

Nếu một khung thiếu kết quả, `scanner_reference` dùng `Scanner` trong `engine/research_model.py`, với thông số hình học mặc định, độc lập với registry. Chỉ xét đuôi nến đóng liên tục, hợp lệ, tối thiểu 24 và tối đa 227 nến. Bước quét 4 nến căn theo UTC. Gộp cấu trúc theo lần xác nhận đầu, yêu cầu điểm hình dạng ≥85%, có ít nhất một nến đóng sau xác nhận và chưa đủ 48 nến. Bỏ mẫu khi giá chạm một trong hai biên bằng giá mở nến kế tiếp ± chiều cao mẫu. Trong cùng một lớp ưu tiên, chọn điểm hình dạng cao nhất, sau đó mốc xác nhận mới nhất và ID để phá hòa.

Nếu không có mẫu đang mở, `historical_reference` chọn pattern được Scanner nhận diện từ các nến trước, với điểm hình dạng ≥85%. Ưu tiên lần xác nhận gần nhất. Mẫu phải đã chạm biên hoặc hết 48 nến và được ghi rõ đã đóng. `coverage.detected=true`, `coverage.active=false`.

Nếu vẫn thiếu, `nearest_shape` so sánh đường đóng cửa 24/48/96 nến của chính coin và khung đó với mẫu đường cong chuẩn bằng 1 trừ RMSE chuẩn hóa. Đây là hình dạng chưa xác nhận, có `status=REFERENCE`, `coverage.active=false`. Điểm hình dạng được giữ nguyên dù thấp hơn 85%. Dữ liệu phẳng, lỗi hoặc thiếu có thể trả `unavailable`.

Các loại bổ sung có `reference_only=true`, `actionable=false`, `prediction=null` và các mức vào lệnh, TP, SL là null. Chúng không ghi vào ledger OOS. `covered_pairs` đếm mọi kết quả có ID, `detected_pairs` đếm pattern qua bộ quét (đang mở hoặc đã đóng), còn `active_pairs` chỉ đếm mẫu có `status=OPEN`. Với snapshot, tắt cảnh báo. Với live, kiểm tra pipeline, `actionable`, `status`, `reference_only` và `bootstrap_snapshot` trước khi phát thông báo.

Worker nền dành cho BTC và các thị trường có registry. Các mã chưa có registry được tải theo yêu cầu, mỗi khung tối đa 1.000 nến, dùng cache theo nến đóng. Mỗi lựa chọn được tính riêng theo khung. Để kiểm định coin mới, bổ sung mã vào `research-settings.json`, chạy quy trình nghiên cứu và khởi động lại service. File `demo-data/liquid/coverage.json` ghi coverage của 126 cặp. Registry hiện có 6 thị trường NEAR/SOL.

`demo_server.py` mặc định dùng snapshot 42 coin, `--legacy` mở các bộ V41 gốc. `tf=auto` được giữ cho client cũ. Trong live nó trả 1h, trong chế độ snapshot tương thích nó chọn một khung ưu tiên. Client nên truyền khung cụ thể và đọc `coverage_by_timeframe`.

## Kiến trúc demo

```text
Web tổng HTTPS + auth
  └─ /similar-pattern/ → reverse proxy → server.py
       ├─ UI V41 + API market/patterns
       ├─ nguồn Binance Spot REST/WebSocket
       ├─ worker scan sau nến đóng + registry BTC/NEAR/SOL
       └─ volume runtime ghi cache/ledger
```

`server.py` là service realtime tham chiếu; `demo_server.py` là snapshot QA offline. Khởi động một worker theo process, không chạy detector riêng cho từng viewer. Khi upstream gián đoạn, UI phải nêu trạng thái stale. Snapshot bootstrap không actionable và không được báo là phát hiện mới.

## Cách nhanh nhất: nhúng V41

Khi chạy cùng Signal (cổng 8765), chạy `python server.py --port 8767` hoặc đặt `GFI_PATTERN_PORT=8767` cho Docker Compose. Mẫu proxy bên dưới dùng cổng 8767.

Đặt `integration/nginx-location.conf` dưới HTTPS/auth của web tổng, trỏ về service Python. Đặt service sau proxy cùng origin để asset/API hoạt động.

```html
<iframe
  title="GFI-Similar-Pattern"
  src="/similar-pattern/?v=41&embed=1&symbol=BTCUSDT&tf=1h"
  style="width:100%;height:900px;border:0"
></iframe>
```

`embed=1` giữ biểu đồ và hai thanh bên, bỏ header nội bộ. Parent đổi query `symbol` và `tf` khi người dùng đổi coin. Danh sách coin lấy từ `/api/assets`. Chart nến là Binance Spot, UTC. Không ghép nguồn futures hoặc sàn khác vào dự báo spot mà không kiểm định lại.

## Contract API cho V41

| Route | Nội dung |
|---|---|
| `GET /api/assets` | coin và khung hỗ trợ |
| `GET /api/market?symbol=BTCUSDT&tf=1h&view=v40` | giá/nến, tín hiệu, pipeline, đường lịch sử đại diện |
| `GET /api/patterns?symbol=BTCUSDT&tf=1h&view=v40` | cập nhật tín hiệu và trạng thái scanner |
| `GET /api/tick?symbol=BTCUSDT&tf=1h` | giá/nến mới cho REST dự phòng |
| `GET /api/health` | trạng thái worker |
| `GET /api/research` | nghiên cứu/registry cho QA |

**Lưu ý:** URL giao diện dùng `v=41`, nhưng API dùng `view=v40` vì V41 vẫn đọc hai đường OHLC đại diện và N theo occurrence từ contract đó. Thử API bằng browser/curl trước khi ghép. HTTP 400 là input không hỗ trợ, 503 là nguồn chưa sẵn, 500 là lỗi xử lý. Frontend cần giữ response cuối và báo retry/stale đúng trạng thái.

Timestamp `candles[].time`, pivot `time`, `available_at`, `detected_at`, `closed_at` là giây UTC. `server_time`, `updated_at`, `statistics_as_of`, `snapshot_as_of` là mili giây. Similarity là 0–100; `configured_win_rate`, `up_probability`, `down_probability` là 0–1. `entry`, `tp`, `sl` là giá tuyệt đối; representative candles chuẩn hóa Entry nguồn = 1. Ví dụ JSON trong `demo-data/BTCUSDT_1h.json.gz`, type tại `integration/api-contract.ts`.

`bootstrap_snapshot=true` đồng nghĩa `actionable=false`, không phát alert mới. `reference_only=true` là mẫu chỉ để tham khảo. Mẫu tham khảo gốc của pipeline NEAR/SOL giữ điều kiện >90%. Mẫu bổ sung có `coverage_kind` như mô tả ở đầu tài liệu. `occurrence_aliases` gom các raw ID cùng cấu trúc vào Entry đầu để giữ lựa chọn khi refresh. Không lấy similarity làm xác suất thắng.

## Ghép trực tiếp vào chart khác

`static/integration/similar-pattern-adapter.js` là adapter **legacy V34** cho Lightweight Charts 5, không phải API TradingView Advanced Charting Library. Nó chưa port renderer mũi tên V41. Nếu web tổng cần dùng chart có sẵn thay vì iframe, Dustin cần chuyển lớp V41 trong `static/forecast-arrows.js` và phần điều phối trong `static/app.js`, giữ invariant: cùng UTC/symbol/timeframe/Entry, không reset zoom khi tiến lùi, chỉ hiển thị PATH, màu nến thật không đổi. Kiểm tra trực quan cả BTC/NEAR/SOL × 15m/1h/4h.

## Vận hành và giới hạn

Worker quét theo nến đóng và có bước bắt kịp khi khởi động. Cùng coin/khung dùng cache theo phiên bản model và nến đóng. `runtime/history/`, `runtime/*-forecast-paths.json.gz`, `runtime/research-registry.json`, `runtime/setups/` phải có và cần volume bền vững cho output mới. `server.py` dựa ThreadingHTTPServer, phù hợp demo sau proxy; khi triển khai lớn tách worker/gateway theo chuẩn hạ tầng công ty. `Dockerfile` và `compose.yaml` chỉ là mẫu, phải build/test riêng trên môi trường đích.
