# AGENTS.md — Quy tắc bắt buộc cho Đề 01 (DA301 - Chẩn đoán biên lợi nhuận bán lẻ công nghệ)

## 1. Bảo toàn dữ liệu gốc & Đầu ra
- **Tuyệt đối không sửa, xóa hoặc ghi đè** bất kỳ tệp nào trong `Du_lieu/De_01/`.
- Mọi kết quả xử lý, bảng sạch, tệp cách ly, biểu đồ, báo cáo và kết quả kiểm thử phải lưu vào thư mục `outputs/`.

## 2. Xử lý dữ liệu bằng Python
- Toàn bộ **48.480 dòng** (`source_A.csv`: 24.000 dòng; `source_B.csv`: 24.480 dòng) và các bảng liên quan (`events.csv`, `items.csv`, `parties.csv`, `units.csv`, `targets.csv`, `context.csv`, `replay_batch.csv`) phải được xử lý 100% bằng mã Python (`pandas`, `numpy`, `scipy`, `matplotlib`, `decimal`).
- **KHÔNG** đưa dữ liệu thô vào prompt hoặc dùng LLM để tính tổng, đếm hay suy đoán số liệu.

## 3. Quy tắc làm sạch, cách ly & ngoại lai
- Đọc dữ liệu bằng thư viện CSV/pandas chuẩn, giữ nguyên dấu vết `source_file` và `source_row` (số dòng dữ liệu, bắt đầu từ 1 sau dòng tiêu đề).
- Chuẩn hóa trước khi kiểm tra: cắt khoảng trắng hai đầu (`strip`), chuyển chữ hoa cho các mã (`record_id`, `store_id`, `product_id`, `customer_id`) và `channel`, `status`. Bỏ dấu phẩy hàng nghìn ở các trường số trước khi chuyển kiểu. Ngày chỉ chấp nhận `YYYY-MM-DD` hoặc `DD/MM/YYYY`.
- **Không tự điền (impute)** mã, ngày hoặc giá bị thiếu -> đưa vào `outputs/quarantine.csv`.
- **Khử trùng lặp (`duplicates.csv`)**: Khử bản ghi lặp theo `record_id` sau chuẩn hóa; giữ 1 bản, lưu bản dư vào `outputs/duplicates.csv`. Nếu gặp trùng `record_id` nhưng nội dung nghiệp vụ khác nhau, dừng hoặc cách ly toàn bộ nhóm mã để kiểm tra.
- **Ngoại lai hợp lệ phải giữ lại và giải thích**, tuyệt đối không tự ý xóa chỉ vì giá trị lớn.
- **Truy vết bắt buộc**: Mọi dòng trong `outputs/quarantine.csv` và `outputs/duplicates.csv` đều phải có đủ 3 cột truy vết: `source_file`, `source_row`, `reason`.
- **Đối soát số dòng**: `raw_rows == clean_rows + quarantine_rows + duplicate_rows` (mỗi dòng đầu vào thuộc đúng 1 tập).
- **Thiếu cột bắt buộc**: Báo lỗi và dừng xuất kết quả phân tích mới; giữ nguyên dữ liệu đầu vào và kết quả hợp lệ trước đó.

## 4. Quy tắc nối bảng & Tính KPI
- Kiểm tra tính duy nhất khóa chính của các bảng danh mục (`units.csv`, `items.csv`, `parties.csv`) trước khi nối nhiều–một.
- Tổng hợp `events.csv` về **1 dòng / `record_id`** (`event_count`, `event_score_mean`, trong đó không có sự kiện thì `event_count = 0`, `event_score_mean = NA`) **trước khi nối**. Sự kiện gắn giao dịch bị cách ly không được kéo giao dịch đó vào bảng phân tích.
- Gộp KPI theo **tháng (`YYYY-MM`) và đơn vị (`store_id`)** trước khi nối `targets.csv` và `context.csv`. Kiểm tra số giao dịch và tổng doanh thu trước/sau khi nối.
- Công thức doanh thu: `r = round(quantity * unit_price * (1 - discount_rate))` trên giao dịch `COMPLETED` (làm tròn `ROUND_HALF_UP` đến VNĐ gần nhất), ngược lại `r = 0`. Giá vốn `c = quantity * unit_cost` trên `COMPLETED`, ngược lại `c = 0`. Lợi nhuận gộp `g = r - c`.

## 5. Quy trình 3 Chốt kiểm tra (Human-in-the-Loop)
Phải **DỪNG lại và báo cáo số liệu** để người dùng duyệt sau mỗi chốt trước khi chuyển sang bước tiếp theo:
1. **Chốt 1 (Làm sạch & Đối soát dòng)**: Báo cáo `raw_rows == clean_rows + quarantine_rows + duplicate_rows`, thống kê lý do cách ly/trùng lặp, báo cáo chất lượng trước/sau.
2. **Chốt 2 (Nối bảng & Tổng hợp)**: Báo cáo kiểm tra số giao dịch và tổng doanh thu trước/sau khi nối `events.csv` và các bảng danh mục (`units.csv`, `items.csv`, `parties.csv`), cũng như tổng hợp theo tháng & đơn vị trước khi nối `targets.csv`/`context.csv`.
3. **Chốt 3 (EDA, Chẩn đoán KPI & QA)**: Báo cáo kết quả phân tích EDA, chẩn đoán KPI Q3 vs Q4 2025, kiểm chứng giả thuyết và kết quả kiểm thử độc lập `qa-independent-check`.
