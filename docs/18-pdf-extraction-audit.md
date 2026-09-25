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

## OCR pilot và quality gate

OCR pilot dùng PDFium render ở scale 2×, RapidOCR 3.9.2, detector PP-OCRv6-small
và recognizer `latin_PP-OCRv5-mobile`. Phiên bản package và SHA-256 của ba model
ONNX đều được khóa trong summary. Recognizer đa ngôn ngữ này có tiếng Việt,
nhưng chất lượng vẫn phải đo trên chính tài liệu HOSE thay vì suy ra từ tên
model. Cấu hình cài đặt theo
[RapidOCR](https://rapidai.github.io/RapidOCRDocs/main/en/install_usage/rapidocr/install/);
phạm vi tiếng Việt của model Latin được đối chiếu với
[PaddleOCR](https://www.paddleocr.ai/v3.3.0/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.html).

```powershell
.\run.ps1 ocr-pilot
```

Pilot xử lý ba tài liệu đầu OCR queue, gồm 14 trang, 480 dòng, 23.536 ký tự và
22 chunk thử nghiệm. Chín dòng ở trang BID đầu tiên được chép tay sau khi xem
ảnh render, tổng cộng 317 ký tự. Kết quả:

- CER: 15,46%;
- CER sau khi bỏ dấu: 2,84%, cho thấy phần lớn lỗi nằm ở dấu tiếng Việt;
- WER: 52,00%;
- tỷ lệ dòng khớp hoàn toàn: 0%;
- quality gate yêu cầu CER không quá 10%: **không đạt**;
- thử tăng render scale từ 2× lên 3× vẫn cho CER 15,46% trên cùng mẫu.

Confidence trung bình ở trang mẫu vẫn khoảng 0,96 dù lỗi dấu tiếng Việt còn
nhiều. Vì vậy confidence của model không được dùng thay cho ground truth. Tất
cả OCR chunk mang `review_status=not_approved`, nằm trong `data/extracted/` và
chưa được hợp nhất vào production RAG.

Ground truth nằm tại `data/annotations/vn30_ocr_pilot_ground_truth.csv`. Audit,
kết quả từng dòng và summary tương ứng nằm trong
`data/documents/vn30_ocr_pilot_audit.csv`,
`data/documents/vn30_ocr_pilot_evaluation.csv` và
`data/documents/vn30_ocr_pilot_summary.json`.
