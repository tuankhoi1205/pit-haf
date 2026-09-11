# M3.2 — Corpus FPT có nguồn chính thức

## Kết quả của mốc

Dashboard không còn dùng tài liệu giả lập. Corpus ban đầu gồm ba bản tóm tắt
được đối chiếu với tài liệu trên website chính thức của FPT:

1. [ĐHĐCĐ FPT năm 2024](https://fpt.com/vi/tin-tuc/dai-hoi-dong-co-dong-thuong-nien-2024),
   trang ghi ngày 10/04/2024.
2. [Thỏa thuận giữa Vingroup và FPT](https://fpt.com/vi/tin-tuc/fpt-ky-ket-hop-tac-voi-vingroup),
   trang ghi ngày 11/04/2024.
3. [Kết quả kinh doanh quý I/2024](https://fpt.com/en/news/doanh-thu-va-loi-nhuan-quy-1-cua-fpt-vuot-ke-hoach-e-ra),
   trang FPT ghi ngày 22/04/2024 và các số liệu doanh thu, lợi nhuận quý I.

Manifest nằm tại `data/documents/fpt_official_2024.jsonl`. Mỗi dòng có URL,
nguồn, thời gian sự kiện, thời gian khả dụng, thời điểm thu thập, cách chứng
minh ngày công bố và cờ `is_synthetic=false`.

## Chính sách khi nguồn chỉ có ngày

Ba nguồn trên không cung cấp giờ công bố lịch sử. Hệ thống không giả định rằng
nhà đầu tư đã thấy tài liệu từ đầu ngày D. Chính sách bảo thủ là:

```text
publisher date = D
available_at = 00:00 ngày D+1, Asia/Ho_Chi_Minh
```

Với `decision_at = 15/04/2024 16:00 +07:00`, hai bài ngày 10 và 11 tháng 4 đủ
điều kiện; kết quả quý I công bố ngày 22 tháng 4 bị loại trước BM25.

## Bộ nạp manifest

`load_document_manifest` kiểm tra:

- JSONL có đủ và đúng trường;
- mọi timestamp có timezone;
- URL dùng HTTPS;
- hostname nằm trong allowlist;
- mã cổ phiếu đúng với corpus yêu cầu;
- không trùng `(document_id, version)`;
- `event_time <= available_at <= retrieved_at`.

Dashboard còn kiểm tra corpus nguồn chính thức không chứa bản ghi có
`is_synthetic=true`.

## Giới hạn khoa học cần công bố

Nội dung trong manifest là bản tóm tắt ngắn được tạo và đối chiếu năm 2026,
không phải raw snapshot được lưu từ năm 2024. Một trang HTML có thể đã được sửa
sau lần công bố đầu tiên. Vì vậy corpus này đủ để kiểm thử pipeline với nguồn
thật nhưng chưa đủ để tuyên bố tái tạo hoàn hảo tập thông tin của năm 2024.

Trước thí nghiệm khóa cần tải raw PDF/HTML, lưu hash và dùng bản lưu web có
timestamp khi có thể. Trong lần chạy downloader ngày 11/09/2026, URL PDF báo
cáo tài chính dùng ở phiên bản manifest trước trả HTTP 404. Corpus chuyển sang
bài kết quả kinh doanh cùng ngày trên website FPT để có nguồn còn truy cập
được; thay đổi này được giữ trong lịch sử Git. Link rot là một lý do cần lưu
raw snapshot sớm.

## Cách trình bày khi bảo vệ

“Tôi tách ngày sự kiện khỏi ngày công bố. Khi nguồn chỉ ghi ngày mà không có
giờ, tôi đẩy `available_at` sang 00:00 ngày kế tiếp. Tôi giữ URL và mô tả bằng
chứng của từng timestamp. Corpus hiện tại là bước xác nhận tích hợp nguồn thật;
thí nghiệm khóa sẽ dùng raw snapshot có hash và ghi rõ mức tin cậy provenance.”
