Bản Qualified42 xét **cấu hình được phép sử dụng** cho mỗi coin và mỗi khung. Một nhóm coin–timeframe đạt coverage khi có ít nhất một cấu hình qua bộ lọc. Số lần pattern đang xuất hiện, pattern lịch sử và hình dạng gần nhất không được tính vào chỉ số này.

Danh sách 42 coin được giữ nguyên từ bản Top42. Ba khung là 15m, 1h và 4h. BTC giữ nguyên bộ cấu hình baseline đã chốt. Với 41 coin còn lại, hệ thống tải toàn bộ lịch sử Binance Spot có sẵn đến mốc nghiên cứu chung, loại nến chưa đóng, rồi kiểm định riêng từng coin và từng khung. Dữ liệu OHLCV, hash dữ liệu, mốc tách và tham số được lưu trong registry và research-evidence.

Bộ lọc admission có các điều kiện sau.

- Win rate **trên 55%**, tính TP trước SL. Mốc đúng 55% không được admission mới.
- Similarity của cấu hình từ **85%** trở lên.
- Đủ số mẫu tại mức sàn đã khai báo của coin và khung đó.
- TP và SL đối xứng **1:1**, thời hạn tối đa **48 nến**, chi phí giả định **0,3%** mỗi vòng.
- Cùng nến chạm cả TP và SL, hoặc hết hạn, được tính là không thắng. Direct và inverse được đánh giá riêng.

Bộ lọc gốc không dùng mean net return làm điều kiện admission. Có 55 cấu hình qua gate nhưng net trung bình sau phí không dương. UI và CSV hiển thị rõ chỉ số này.

Các mức sàn số mẫu có thể dùng theo từng khung được khai báo trước trong qualification-policy.json.

| Khung | Sàn gốc | Các nấc bổ sung được phép | Sàn thấp nhất |
|---|---:|---|---:|
| 15m | 100 | 75, 50, 40, 30, 25 | 25 |
| 1h | 75 | 50, 30, 25, 20, 15 | 15 |
| 4h | 50 | 30, 20, 15, 12, 10 | 10 |

Việc giảm số mẫu được người dùng cho phép. Mỗi nhóm chọn nấc cao nhất có ít nhất một cấu hình đạt. Các cấu hình có số mẫu thấp hơn sàn gốc được gắn nhãn ít mẫu. Ngưỡng win rate vẫn trên 55%.

Hệ thống ưu tiên giữ cấu hình và calibration gốc nếu đã có cấu hình đạt tại các mức sàn cho phép. Nếu nhóm còn thiếu, lượt nghiên cứu bổ sung xét các ngưỡng similarity 0,85/0,90/0,95 và hệ số khoảng cách TP/SL đối xứng 0,25/0,50/0,75/1,00/1,25/1,50 so với chiều cao mẫu. Các preset detector bổ sung thay đổi pivot radius, EMA và ZigZag, nhưng vẫn dùng nến đã đóng. Tham số đầy đủ nằm trong setups-extra và research-evidence. Tham số không được thay đổi ngầm giữa research và live.

Calibration gốc dùng OHLC trong 20% đầu lịch sử, sau đó cố định khi đánh giá phần còn lại. Các lượt bổ sung, chọn cấu hình và chọn sàn số mẫu đã dùng kết quả lịch sử đã được xem. Đây là qualification theo bộ lọc được khai báo, mang tính nghiên cứu thăm dò. Các occurrence có thể chồng lấn và không độc lập. Cờ statistical_evidence_5pct giữ false. Coverage 126 nhóm không chứng minh 126 chiến lược có lợi thế độc lập hay sẽ có lợi nhuận sau phí. Cần tích lũy dữ liệu forward sau activation để kiểm tra tiếp.

Bản ghi của mỗi cấu hình có tên pattern, detector, variant, config_id, similarity threshold, risk multiplier, số mẫu, số thắng, win rate, chi phí, expectancy và mốc nghiên cứu. Registry runtime chỉ chứa các cấu hình đã qua bộ lọc. Research-results và research-evidence giữ các kết quả đã thử, gồm cả cấu hình không đạt.

API dùng các route sau.

| Route | Nội dung |
|---|---|
| /api/assets | Danh sách đúng 42 coin |
| /api/coverage?symbol=HYPEUSDT | Ba nhóm cấu hình của coin và số nhóm qua lọc |
| /api/qualification?symbol=HYPEUSDT&tf=4h | Danh sách cấu hình qua lọc của đúng coin và khung |
| /api/market?symbol=HYPEUSDT&tf=4h&view=v40 | Giá/nến, occurrence đã qua lọc live và cấu hình được admission |
| /api/patterns?symbol=HYPEUSDT&tf=4h&view=v40 | Cập nhật occurrence và cấu hình |

UI hiển thị bảng cấu hình ngay cả khi chưa có occurrence đang mở. Ba nút timeframe cho biết số cấu hình được phép dùng. Trạng thái pipeline cho biết worker đã đồng bộ đến đâu và gate live còn hiệu lực hay không.

Worker live chỉ chạy các cấu hình nằm trong registry. Các bộ đếm được dựng lại trên cùng lịch sử, calibration, similarity và hệ số rủi ro đã kiểm định. Win rate live xuống dưới 55% hoặc không đủ số mẫu sẽ tạm dừng phát tín hiệu. Mẫu tham khảo và hình dạng gần nhất không được dùng để lấp coverage. Dữ liệu lịch sử phục vụ nghiên cứu được giữ nguyên, dữ liệu live thiếu được tải bù riêng.

BTC sử dụng baseline có sẵn, không được tuyên bố là lượt OOS mới của bản này. Registry thống kê mới dành cho 123 nhóm của 41 coin còn lại. Báo cáo ghi riêng ba nhóm baseline BTC.

Các cấu hình mới chưa có thư viện đường forecast được tái kiểm định theo tham số mới. API để prediction=null cho chúng. Bộ forecast cũ của V41 không được dùng để suy diễn cho cấu hình mới.

Chạy các lệnh sau để kiểm tra bản giao.

```sh
python -m pip install -r requirements-lock.txt
python tools/audit_qualification.py --check
python tools/preflight.py --runtime
python tools/verify_bundle.py
python tests/test_qualification.py
node tests/test_qualified_configurations.cjs
```

Các script nghiên cứu có thể chạy tiếp từ các job đã hoàn tất. Lịch sử giá nằm trong runtime/history, setup trước kiểm định nằm trong runtime/setups hoặc runtime/setups-extra. Kết quả ứng viên đầy đủ được nén trong research-evidence. Các thư mục qualification-jobs, qualification-extra, qualification-refined và qualification-dense ở thư mục cha là bộ đệm cho quá trình build, không phải điều kiện để chạy service đã được bàn giao.
