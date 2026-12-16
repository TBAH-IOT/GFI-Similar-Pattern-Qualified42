Bản này tích hợp theo **cấu hình qua bộ lọc**, tách riêng với occurrence đang mở. Xem [quy tắc qualification](QUALIFICATION-VI.md) và [báo cáo 126 nhóm](../qualification-coverage.json).

Khởi động bản offline bằng `python demo_server.py --port 8767`. Nó hiển thị snapshot giá cùng danh sách cấu hình đã admission. Khởi động live bằng `python server.py --port 8765 --workers 2`. Scheduler giới hạn số worker đang chạy và cập nhật theo nến đóng. Registry của 41 coin có thể cần thời gian replay khi cold start, nhưng danh sách cấu hình có thể được đọc ngay qua API.

Ví dụ iframe cùng origin có thể dùng URL sau.

```html
<iframe title="GFI Qualified Patterns"
  src="/similar-pattern/?v=41&embed=1&symbol=HYPEUSDT&tf=4h"
  style="width:100%;height:1100px;border:0"></iframe>
```

Parent truyền coin và khung rõ ràng. Coin được lấy từ /api/assets, ba khung cấu hình là 15m, 1h và 4h. Khung 1d chỉ có giá.

GET /api/coverage?symbol=HYPEUSDT trả expected_pairs=3, qualified_pairs và frames. Mỗi frame có qualified_configs, low_sample_configs và danh sách configs. Đây là số cấu hình được admission, không phải số pattern đang mở.

GET /api/qualification?symbol=HYPEUSDT&tf=4h trả đúng một frame. GET /api/market và /api/patterns có thêm qualification, qualification_by_timeframe và qualification_as_of. Nếu signals rỗng, UI vẫn phải hiển thị danh sách cấu hình từ qualification.configs.

Mỗi cấu hình có config_id riêng cho bộ tham số. Khi xử lý một occurrence, phải giữ đúng config_id của nó. Không ghép win rate từ một cấu hình với mức TP/SL hoặc calibration của cấu hình khác. Baseline BTC có source=frozen_btc, các cấu hình mới có source=historical_oos_exploratory.

Khi hiển thị số mẫu, dùng validation_samples, minimum_samples và low_sample từ chính cấu hình. Số mẫu thiếu của baseline BTC được hiển thị là chưa có thông tin trong bản ghi, không tự điền số ước lượng.

Một occurrence chỉ được dùng để phát thông báo khi nguồn live sẵn sàng, actionable=true, reference_only không phải true, bootstrap_snapshot không phải true và timestamp mới trong phiên. Snapshot offline luôn để actionable=false. Cấu hình qua lọc có thể chưa có occurrence, và gate live có thể tạm tắt khi thống kê cập nhật xuống dưới ngưỡng.

Timestamp nến và signal là giây UTC. server_time, updated_at, qualification_as_of và activated_at là mili giây UTC. Similarity trong signal là 0–100, threshold trong cấu hình và win_rate là 0–1.

Giữ service sau gateway HTTPS/auth khi tích hợp web công ty. ThreadingHTTPServer là service tham chiếu, chưa được kiểm thử tải production. Docker và reverse proxy phải được kiểm tra trong hạ tầng triển khai.

Phiên bản trước dùng /api/coverage để đếm hình dạng hoặc occurrence. Contract đó được thay bằng qualification trong bản này. Các helper intraday.py được giữ để đối chiếu phiên bản trước, nhưng không được dùng để admission hay lấp số nhóm đạt chuẩn.
