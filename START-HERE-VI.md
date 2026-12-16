Bản Qualified42 bàn giao 126 nhóm cấu hình đã qua bộ lọc. Ba nhóm BTC dùng baseline gốc, 123 nhóm còn lại có kết quả nghiên cứu riêng.

1. Cài `python -m pip install -r requirements-lock.txt`.
2. Chạy `python tools/audit_qualification.py --check`.
3. Chạy `python tools/preflight.py --runtime` và `python tools/verify_bundle.py`.
4. Mở START_QUALIFIED42.cmd hoặc chạy `python demo_server.py --port 8767 --open`.
5. Chạy `python server.py --port 8765 --workers 2 --open` nếu cần live.

Xem bảng cấu hình trên từng coin và khung. Các cấu hình ít mẫu được đánh dấu riêng. Snapshot offline không phát cảnh báo giao dịch. Xem README.md và docs/QUALIFICATION-VI.md để đọc đầy đủ tiêu chí và giới hạn của lượt nghiên cứu.
