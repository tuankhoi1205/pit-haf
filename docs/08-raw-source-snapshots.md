# M3.4 — Raw snapshot nguồn chính thức

## Mục tiêu

Manifest hiện tại chứa bản tóm tắt đã kiểm chứng. Mốc này thêm một pipeline
riêng để tải và đóng băng bytes gốc từ từng `source_url`, giúp trả lời câu hỏi:
“LLM và người làm thí nghiệm đã đối chiếu chính xác phiên bản tài liệu nào?”

```text
Official manifest
      ↓
HTTPS host allowlist
      ↓
Download HTML/PDF với giới hạn 30 MiB
      ↓
SHA-256 của bytes gốc
      ↓
Content-addressed blob + immutable retrieval record
```

## Cách chạy

```powershell
.\run.ps1 snapshot
```

Nếu PowerShell chặn script:

```powershell
.\.venv\Scripts\python.exe -m pit_haf.ingestion.raw_snapshot `
  --manifest data/documents/fpt_official_2024.jsonl `
  --output data/raw `
  --ticker FPT `
  --allowed-host fpt.com
```

`data/raw/` được bỏ qua khỏi Git vì chứa bản sao HTML/PDF từ nguồn ngoài.
Mỗi document version có hai vùng:

- `blobs/<sha256>.html|pdf`: bytes tải về, định danh bằng nội dung;
- `records/<retrieved_at>__<sha256>.json`: metadata của từng lần thu thập.

Nếu nội dung nguồn thay đổi, hash và blob path cũng thay đổi. Downloader không
ghi đè blob trước đó. Nếu cùng nội dung được tải lại ở thời điểm khác, blob được
tái sử dụng nhưng có retrieval record mới.

## Trường audit

Record JSON lưu:

- `source_url` và `final_url` sau redirect;
- `event_time`, `available_at` và `retrieved_at`;
- HTTP status, content type và số byte;
- `raw_sha256`;
- hash của bản ghi manifest;
- `ETag` và `Last-Modified` khi server cung cấp.

URL ban đầu và mọi redirect đều phải dùng HTTPS và có hostname trong allowlist.
Pipeline chỉ chấp nhận HTML hoặc PDF, từ chối body rỗng và giới hạn kích thước
để tránh tải nhầm nội dung không kiểm soát. Lệnh batch thử tất cả URL và trả
riêng danh sách `snapshots` cùng `failures`; chỉ cần một nguồn lỗi thì exit code
là 1 để quy trình tự động không coi lần thu thập thiếu là thành công.

Sau khi tải, PDF phải có magic bytes `%PDF-`; HTML phải chứa tiêu đề từ manifest
sau khi chuẩn hóa Unicode entity và khoảng trắng. Kết quả kiểm tra được ghi vào
`content_validation`, nhờ đó trang lỗi trả HTTP 200 không tự động được chấp nhận.

## Giới hạn khoa học

Snapshot được tải năm 2026 chứng minh nội dung nhìn thấy ở thời điểm thu thập
năm 2026. Nó không tự chứng minh bytes đó giống hệt phiên bản công khai năm
2024. Thí nghiệm khóa vẫn cần snapshot được thu thập gần thời gian phát hành
hoặc bản lưu web có timestamp độc lập.

## Cách trình bày khi bảo vệ

“Tôi tách ba mốc: event time, available time và retrieval time. File được đặt
tên theo SHA-256 nên thay đổi trên website tạo artifact mới thay vì âm thầm
thay dữ liệu cũ. Raw snapshot năm 2026 tăng khả năng audit, nhưng không được sử
dụng để tuyên bố đã sở hữu nguyên trạng website năm 2024.”
