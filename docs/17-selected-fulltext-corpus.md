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

## Pilot raw snapshot và dung lượng

Sáu PDF FPT đã được tải thử bằng `pit_haf.ingestion.raw_snapshot`: ba công bố và
ba báo cáo tài chính. Tất cả đều có chữ ký `%PDF`, content hash và record bất
biến. Raw bytes nằm trong `data/raw/` và không đưa vào Git.

```powershell
.\run.ps1 snapshot-inventory
```

Inventory hiện có:

- 6 file `captured`;
- 1.610 file `pending`;
- 0 file lỗi;
- 37,17 MiB đã tải.

Ba công bố mẫu trung bình 0,90 MiB; ba báo cáo tài chính mẫu trung bình 11,49
MiB. Ngoại suy thô cho 1.616 attachment cho kết quả khoảng 11 GiB. Đây chỉ là
ước lượng từ sáu file, không phải kích thước cam kết. Vì vậy lần tải toàn bộ cần
chạy theo batch có quota dung lượng, resume từ inventory và ghi lỗi từng file.

Mốc này mới chứng minh đường dữ liệu từ catalog tới PDF thật. Full-text RAG chỉ
được tuyên bố sau khi PDF được trích text, kiểm tra tỷ lệ trang có nội dung và
đưa các chunk giữ nguyên `available_at` vào Temporal Document Store.
