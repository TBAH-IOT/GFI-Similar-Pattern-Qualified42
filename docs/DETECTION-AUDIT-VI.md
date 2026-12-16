Tài liệu lưu trữ của bản V41/Top42 trước đây. Bản Qualified42 dùng tiêu chí cấu hình qua bộ lọc trong [QUALIFICATION-VI.md](QUALIFICATION-VI.md).

Bản 42 coin có đủ **126/126 cặp đã được Scanner nhận diện pattern với điểm hình dạng từ 85% trở lên**. Tại mốc 16/12/2026 05:26:20 UTC, bộ quét nhận diện 118 mẫu tham khảo đang mở. Tám cặp còn lại dùng pattern đã xác nhận trong lịch sử, hiện đã đóng và có nhãn riêng. Snapshot không cần dùng nearest shape. Cả 126 lựa chọn trong snapshot đều có `reference_only=true`, không có dự báo hay quyền phát cảnh báo giao dịch. [Audit từng cặp](../demo-data/liquid/legacy-shape-coverage.json) lưu đầy đủ kết quả.

Các số 56/168, 153/51.744, 129 occurrences sau activation và 53/56 forecast trong ảnh được dùng làm bối cảnh. Repo gốc bàn giao chỉ có baseline BTC và sáu thị trường NEAR/SOL, 1d đang tắt tìm pattern. Không có ledger và dữ liệu đúng thời điểm của bản production 42 coin × 4 khung để tái lập các số trong ảnh. Báo cáo dưới đây đối chiếu mã nguồn và dữ liệu có trong bản giao.

1. **Tần suất nhận diện và coverage theo model gốc.** Scanner có thể trả nhiều nhãn cùng cấu trúc và nhiều method. Qualification là lớp lọc khác. Mẫu đã từng xuất hiện có thể hết hạn hoặc chạm biên nên historical coverage cao và active coverage thấp có thể đồng thời xảy ra. Bản gốc không đặt cam kết mỗi coin luôn có pattern đang mở. Lớp hiển thị mới chọn riêng từng khung, ưu tiên mẫu đang mở rồi đến pattern lịch sử đã đóng.

2. **Coverage 15m và 1h so với 4h.** Mọi khung có giới hạn 48 nến. Theo thời gian thực, mức tối đa lần lượt là 12 giờ, 48 giờ và 192 giờ. Điều này giúp giải thích chênh lệch số mẫu tồn tại tại một thời điểm, nhưng chưa chứng minh nguyên nhân duy nhất của audit trong ảnh. Ngưỡng mẫu OOS và lịch sử mỗi khung cũng khác. Sau khi đo cùng bộ 42 coin, benchmark mô tả ở bảng dưới cho thấy 15m có nhiều detections/ngày hơn, nhưng thời gian tồn tại ngắn hơn.

3. **Tỷ lệ qualified 0,296% và thiếu qualified active.** Chưa thể kết luận tỷ lệ trong ảnh là bình thường hoặc lỗi chỉ từ một số tổng. Registry được giao có 18/1.848 cấu hình qua gate, khoảng 0,974%, trên NEAR/SOL × 3 khung. Có 1.092 hàng thiếu số mẫu, 738 hàng không vượt win rate 55% và 18 qualified. Cờ `statistical_evidence_5pct` đều false. Gate hiện xét số mẫu và tỷ lệ thắng, còn pattern đang mở phải có occurrence còn hiệu lực đúng thời điểm. Một cấu hình qualified trong lịch sử không đảm bảo đang có occurrence mở. [Registry](../runtime/research-registry.json) và [diagnostics](../demo-data/liquid/detection-diagnostics.json) lưu các mẫu số này. Chưa kiểm định OOS cho 39 coin mới.

4. **Threshold, pivot, lookback và method.** `engine/research_model.py` dùng score tối thiểu 0,85 cho mẫu năm điểm, tối đa 120 nến và pivot cuối không cũ hơn 10 nến. Pivot mặc định có radius 4, EMA span 5 và peak radius 3, ZigZag reversal 0,5%. Registry có tham số calibration riêng cho từng coin/khung. Curve dùng cửa sổ 24/48/96, 32 điểm chuẩn hóa, stride 4, score ≥0,85 và correlation ≥0,80. Các mẫu breakout còn chờ điều kiện phá biên, pending curve hết sau 12 nến. Các pattern chuyên biệt dùng quy tắc riêng, có thể chấm score 1 khi điều kiện đúng. Có tên mẫu weekly trong thư viện nhưng khung tuần không chạy trong ba khung intraday. Điểm 100% không biểu thị xác suất thắng.

5. **Lifecycle, expiry và TP/SL.** Research và expanding live vào lệnh tại Open của nến sau xác nhận. Khoảng cách TP và SL bằng chiều cao mẫu, thời hạn 48 nến. Cùng nến chạm cả hai biên được tính AMBIGUOUS và không thắng. Chạm SL qua gap tính giá Open bất lợi hơn. EXPIRED được tính không thắng. `tests/test_lifecycle_parity.py` đối chiếu các nhánh TP, SL, AMBIGUOUS, EXPIRED, PENDING và stop gap ở cả LONG/SHORT, trên ba khung. Lớp shape tham khảo dùng các biên này chỉ để kiểm tra còn mở, không cung cấp mức giao dịch ra UI.

6. **Parity production realtime và research.** Research và expanding live cùng gọi `Scanner.step`. Kiểm thử mới so sánh raw detections ở chế độ research `detail=False` với incremental `detail=True`, chia thành các nhóm 17 nến, cùng dữ liệu và calibration của sáu registry market. Tất cả khớp. Tổng 47 ca kiểm thử lifecycle, detector mode và biên gate đã qua. Đây chưa phải kiểm thử end-to-end với bản production trong ảnh. BTC dùng pipeline baseline riêng. Lớp phủ hình dạng mới dùng mặc định và đuôi tối đa 227 nến, nên không dùng kết quả này làm bằng chứng tương đương thống kê với pipeline OOS có calibration và lịch sử dài.

7. **Calibration và cập nhật cấu hình.** `research_runner.py` lấy 20% đầu đo noise/volatility từ OHLC, khóa tham số rồi kiểm định 80% sau. Nếu cùng split policy, các market đã tồn tại dùng lại calibration và mốc test. Live chỉ mở rộng counters, không tự fit lại. Registry có ladder số mẫu theo từng khung và đã chọn nấc dựa trên holdout outcomes. Kết quả vì vậy mang tính thăm dò. Việc tái calibration cần phiên bản cấu hình mới và dữ liệu kiểm định tiếp theo, không thể chứng minh chất lượng bằng cách chỉ hạ gate để đủ số mẫu.

8. **Historical analogue và forecast.** Đường nguồn phải cùng mẫu, hướng/variant, cùng khung, có đủ horizon và đã quan sát xong trước Entry mục tiêu. Server ưu tiên cùng method, có fallback method và peer được khai báo. Dữ liệu thiếu timestamp bị loại. Với đường vẽ 10 nến, code có thể chọn đại diện khi chỉ có một đường hợp lệ. Ngưỡng 20 neighbors trong `occurrence_horizon_v40.py` dùng để kéo dài N theo dữ liệu trước Entry, không phải ngưỡng admission của dự báo cơ sở. Chưa có ràng buộc số analogue tối thiểu đã được chứng minh đủ độ tin cậy cho cả 42 coin. Vì vậy 126 lựa chọn shape mới để `prediction=null`. Tỷ lệ forecast 53/56 trong ảnh chưa được tái lập.

9. **Benchmark tần suất, thời gian mở và coverage.** Chạy `python tools/diagnose_detection.py` để tái tạo [benchmark](../demo-data/liquid/detection-diagnostics.json). Dùng 1.000 nến đóng mỗi cặp, Scanner mặc định, gộp cấu trúc ở lần xác nhận đầu và bỏ 120 nến đầu khi đếm tần suất. Đây là thống kê mô tả hình học trên các khoảng lịch khác nhau. Có nhiều nhãn tương quan, không diễn giải số detections thành số giao dịch độc lập. Thời gian mở là trung vị theo các occurrence đã kết thúc, còn frequency là trung vị của 42 coin. Các số này không phải dự báo hoạt động tương lai hoặc kiểm định OOS.

10. **Mở rộng coverage và chất lượng.** Bản giao triển khai kết quả riêng cho 42 × 3 và ghi rõ trạng thái đang mở hoặc lịch sử đã đóng. API đếm riêng `covered_pairs`, `detected_pairs` và `active_pairs`. Nearest shape chỉ là fallback khi không có cả hai loại pattern, và không được tính là đã nhận diện. Có script tải snapshot, audit 126 cặp, benchmark và kiểm thử HTTP ở toàn bộ 42 coin. Bước để đánh giá chất lượng giao dịch trên 39 mã mới vẫn cần backfill đủ lịch sử, khóa cấu hình, chạy kiểm định theo thời gian và đo forward sau activation. Bản giao chưa thực hiện công việc nghiên cứu đó, nên không tuyên bố mọi coin và mọi khung có tín hiệu qualified.

| Khung | Trung vị occurrences/ngày/coin | Trung vị thời gian mở | Giới hạn thời gian mở |
|---|---:|---:|---:|
| 15m | 24,82 | 25 nến, 6,25 giờ | 12 giờ |
| 1h | 7,27 | 20 nến, 20 giờ | 48 giờ |
| 4h | 1,95 | 17 nến, 68 giờ | 192 giờ |

Các lệnh đối chiếu chính có thể chạy offline sau khi cài dependencies.

```sh
python tools/audit_coverage.py --check
python tests/test_intraday.py
python tests/test_lifecycle_parity.py
python tests/test_handoff.py
python tools/model_identity.py --check-registry
python tools/verify_bundle.py
```

Lệnh `python tools/audit_coverage.py --require-active` cố ý trả mã lỗi khi vẫn còn cặp chỉ có pattern lịch sử hoặc nearest shape. Với snapshot này, lệnh báo 118/126 active và 8 mẫu lịch sử đã đóng. Không dùng tổng 126 kết quả hiển thị để tuyên bố 126 pattern được xác nhận đang mở.
