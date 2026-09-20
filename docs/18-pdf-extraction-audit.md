# Audit trích PDF và hàng đợi OCR

## Hợp đồng trích xuất

`pit_haf.ingestion.pdf_extraction` chỉ đọc snapshot đã vượt kiểm tra metadata,
manifest content hash, byte length và SHA-256. Mỗi trang được trích bằng
`pypdf 6.19.0`, chuẩn hóa khoảng trắng rồi chia thành chunk tối đa 1.600 ký tự.
Mỗi chunk là một `TemporalDocument` hợp lệ và giữ nguyên:

- ticker, `event_time`, `available_at` và URL chính thức của tài liệu cha;
- SHA-256 của raw PDF;
- số trang và phiên bản extractor trong `availability_evidence`;
- `is_synthetic=false`.

Một trang được tính là có text khi có ít nhất 40 ký tự. Tài liệu có text trên
ít nhất 50% số trang được gắn `text_ready`; tài liệu có một phần text dưới
ngưỡng được gắn `partial_text`; tài liệu không có trang đạt ngưỡng được gắn
`ocr_required`. Chunk của `ocr_required` bị loại khỏi retrieval cho đến khi có
OCR và audit riêng.

Lệnh tái lập:

```powershell
.\run.ps1 pdf-extract
```

## Kết quả batch đầu

Trên 142 PDF đã capture:

- 32 tài liệu `text_ready`;
- 110 tài liệu `ocr_required`;
- 0 tài liệu lỗi và 0 lỗi ở cấp trang;
- 640 trang tổng cộng, 104 trang có text layer đạt ngưỡng;
- 205.285 ký tự và 181 chunk từ 16 ticker.

Manifest chunk sinh ra ở
`data/extracted/vn30_fulltext_chunks_2022_2025.jsonl`. File này được tạo lại từ
raw snapshot nên không đưa vào Git. SHA-256 của manifest chunk được khóa trong
`data/documents/vn30_pdf_extraction_summary_2022_2025.json`.

`data/documents/vn30_pdf_extraction_audit_2022_2025.csv` ghi kết quả theo từng
PDF. `data/documents/vn30_ocr_queue_2022_2025.csv` chứa 110 file scan, giữ thứ
tự ưu tiên của download plan và số decision point tham chiếu để bước OCR xử lý
tài liệu có tác động lớn trước.

## Kiểm tra tích hợp

Toàn bộ 181 chunk đã được nạp lại bằng strict document-manifest loader rồi đưa
vào `TemporalDocumentStore`. Truy vấn smoke test trên 16 ticker trả 47 kết quả;
tất cả audit đều thỏa `available_at <= decision_at`.

Kết quả này chứng minh đường đi PDF thật → text theo trang → chunk có provenance
→ PiT gate đã chạy. Nó chưa chứng minh full-text coverage cho toàn VN30 vì còn
110 PDF cần OCR và 1.474 attachment chưa tải.
