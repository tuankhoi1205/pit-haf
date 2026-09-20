# Corpus toàn văn chọn lọc và attachment manifest

## Mục tiêu

Catalog HOSE có 13.018 bản ghi. Tải toàn bộ ngay từ đầu vừa tốn dung lượng, vừa
đưa nhiều công bố ít liên quan vào thí nghiệm. Bước này tạo một tập đủ lớn,
gắn trực tiếp với decision point và vẫn giữ báo cáo tài chính cốt lõi.

## Quy tắc chọn

`pit_haf.ingestion.corpus_selection` lấy hợp của hai nhóm:

1. báo cáo tài chính không ghi rõ là bản riêng, riêng lẻ hoặc công ty mẹ;
2. tài liệu từng xuất hiện trong top-5 của PiT retrieval tại ít nhất một
   decision point.

Nhóm thứ hai bảo đảm mọi bằng chứng đã dùng trong audit retrieval đều có đường
đến toàn văn. Nhóm thứ nhất bổ sung báo cáo tài chính hợp nhất, tổng hợp hoặc
không ghi rõ phạm vi, vì truy vấn metadata trước đây chỉ đưa 8 báo cáo tài chính
vào top-5.

Kết quả:

- 1.577 tài liệu cha;
- 36 mã cổ phiếu;
- phủ 1.410/1.410 decision point;
- 920 tài liệu được chọn bởi quy tắc báo cáo tài chính cốt lõi;
- 661 tài liệu được chọn bởi PiT top-5; bốn tài liệu thuộc cả hai nhóm;
- tổng theo loại: 924 báo cáo tài chính và 653 công bố doanh nghiệp.

Lệnh tái lập:

```powershell
.\run.ps1 corpus-select
```

Output chính là `data/documents/vn30_selected_corpus_2022_2025.jsonl`. Mỗi dòng
ghi lý do chọn và số decision point đã tham chiếu tới tài liệu đó.

## Resolve attachment HOSE

Báo cáo tài chính đã có URL PDF trực tiếp. Công bố doanh nghiệp chỉ có endpoint
attachment, nên `pit_haf.ingestion.attachment_resolver` gọi API HOSE và cache
từng phản hồi riêng. `available_at` của file bằng thời điểm muộn nhất giữa thời
gian công bố cha, `publishDate` và `createdDate` của attachment.

```powershell
.\run.ps1 attachments
.\run.ps1 snapshot-manifest
```

Toàn bộ 1.577 tài liệu cha resolve thành công, tạo 1.616 attachment. Số file lớn
hơn số tài liệu vì một số công bố có nhiều attachment. Không có dòng lỗi hoặc
metadata-only. Snapshot manifest chuẩn hóa toàn bộ file thành
`TemporalDocument`, khóa 36 ticker, URL chính thức, timestamp và provenance.

## Download plan và raw snapshot có resume

`pit_haf.ingestion.download_plan` xếp toàn bộ 1.616 attachment theo thứ tự có
thể tái lập:

1. 700 attachment từng xuất hiện trong PiT top-5, số decision point tham chiếu
   giảm dần;
2. 916 báo cáo tài chính cốt lõi còn lại;
3. trong cùng mức ưu tiên: ticker, `available_at`, `document_id`.

```powershell
.\run.ps1 download-plan
.\run.ps1 snapshot-batch
.\run.ps1 snapshot-inventory
```

Downloader kiểm tra lại metadata, manifest content hash, byte length, SHA-256
và chữ ký PDF trước khi tái sử dụng file cũ. File hợp lệ không tính vào quota.
File bị sửa được ghi là lỗi thay vì âm thầm tải đè. Mỗi lần `snapshot-batch`
dùng soft quota 128 MiB và giới hạn 50 MiB mỗi file. Quota được kiểm tra trước
mỗi request nên tổng mới có thể vượt tối đa kích thước một file. Log chi tiết
của batch gần nhất nằm trong `data/cache/vn30_snapshot_batch_latest.json`; đây
là artifact vận hành và không đưa vào Git.

## Batch đầu và dung lượng

Batch đầu tải 136 PDF mới (133,71 MiB), nhận lại 6 PDF FPT pilot đã có và không
gặp lỗi. Tổng mới vượt quota 128 MiB là 5,71 MiB do file cuối phải hoàn thành
trước khi biết kích thước thực. Raw bytes nằm trong `data/raw/` và không đưa
vào Git.

Inventory sau batch có:

- 142 file `captured`;
- 1.474 file `pending`;
- 0 file lỗi;
- 170,88 MiB đã tải.

Ước lượng ban đầu khoảng 11 GiB được suy ra từ sáu file pilot, nên chỉ dùng để
lập kế hoạch dung lượng. Các batch tiếp theo tiếp tục bằng cùng lệnh; downloader
resume từ raw snapshot đã kiểm chứng và chỉ dùng quota cho file mới.

Batch hiện tại đã được trích text và kiểm tra theo trang. Kết quả, giới hạn OCR
và smoke test Temporal Document Store được ghi tại
`docs/18-pdf-extraction-audit.md`. Full-text RAG toàn corpus chỉ được tuyên bố
sau khi xử lý OCR queue và tải các batch còn lại.
