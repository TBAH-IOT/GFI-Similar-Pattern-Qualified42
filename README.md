# GFI Similar Pattern · Qualified42

**Đủ 42 coin × 3 khung 15m, 1h và 4h, mỗi nhóm có ít nhất một cấu hình pattern được phép sử dụng.** Coverage được đếm theo cấu hình đã qua bộ lọc. Các occurrence đang mở, pattern lịch sử và hình dạng gần nhất không được dùng để lấp số nhóm đạt.

Kết quả có **211 cấu hình**, gồm 196 cấu hình từ lượt nghiên cứu của 41 coin và 15 cấu hình BTC baseline có sẵn.

| Khung | Nhóm có cấu hình qua lọc | Số cấu hình |
|---|---:|---:|
| 15m | 42/42 | 68 |
| 1h | 42/42 | 73 |
| 4h | 42/42 | 70 |
| Tổng | **126/126** | **211** |

[Audit 126 nhóm](qualification-coverage.json) · [CSV một cấu hình đại diện cho mỗi nhóm](qualified-configurations.csv) · [Registry runtime](runtime/research-registry.json) · [Quy tắc kiểm định](docs/QUALIFICATION-VI.md) · [API tích hợp](docs/INTEGRATION-VI.md)

Danh sách 42 coin được giữ nguyên. Dữ liệu kiểm định chốt lúc 13 giờ 07 phút ngày 16/12/2026, giờ Việt Nam. Lịch sử được lấy từ Binance Spot từ thời điểm niêm yết có dữ liệu. Bộ nghiên cứu đã thực hiện 135.828 lượt đánh giá cấu hình ứng viên, lưu cả kết quả không đạt trong research-evidence.

Ngưỡng win rate vẫn **trên 55%**, similarity từ **85%**, TP/SL đối xứng **1:1**, thời hạn **48 nến** và chi phí giả định **0,3%** mỗi vòng. Người dùng cho phép giảm số mẫu cho nhóm khó đạt. Sàn thấp nhất được chọn là **25/15/10 mẫu** tương ứng 15m/1h/4h.

Có 105 nhóm mang nhãn ít mẫu so với sàn gốc 100/75/50. Trong đó, 46 nhóm dùng sàn thấp hơn mức thấp nhất của bản cũ 50/30/20. Giao diện và registry ghi rõ số mẫu của từng cấu hình. Có 55 cấu hình qua gate win rate/số mẫu nhưng net trung bình sau phí không dương. Net được hiển thị riêng để người dùng đánh giá. Các cấu hình đã được chọn sau khi xem kết quả lịch sử nên mang tính thăm dò, chưa có xác nhận độc lập hoặc forward về lợi thế giao dịch. BTC giữ baseline gốc, không được tính là lượt OOS mới.

Cài thư viện và mở giao diện offline bằng các lệnh sau.

```sh
python -m pip install -r requirements-lock.txt
python tools/audit_qualification.py --check
python demo_server.py --port 8767 --open
```

Trên Windows có thể mở START_QUALIFIED42.cmd sau khi cài dependencies. Thử [HYPE 4h](http://127.0.0.1:8767/?symbol=HYPEUSDT&tf=4h) hoặc [BTC 1h](http://127.0.0.1:8767/?symbol=BTCUSDT&tf=1h). Bảng cấu hình hiển thị tên pattern, bộ tìm, ngưỡng similarity, số mẫu, win rate và hệ số biên TP/SL. Bảng vẫn hiển thị khi chưa có occurrence đang mở.

Để chạy live, dùng `python server.py --port 8765 --workers 2 --open`. Worker replay và cập nhật các cấu hình được admission, theo nến đóng, với concurrency được giới hạn. Gate live tiếp tục theo dõi win rate và có thể tạm dừng tín hiệu khi không còn đủ điều kiện.

Kiểm tra bản giao bằng `python tools/preflight.py --runtime`, `python tools/verify_bundle.py` và `python tests/test_qualification.py`. Runtime và research đã được đối chiếu chính xác số mẫu và số thắng ở các cấu hình đại diện có tham số mở rộng.

Forecast cho các cấu hình mới chưa được tái kiểm định và để prediction=null. Các thư viện forecast V41 cũ chỉ là dữ liệu lưu trữ, không được ghép vào cấu hình mới. Service Python là bản tham chiếu, chưa kiểm thử Docker, tải production hoặc tích hợp hạ tầng công ty.
