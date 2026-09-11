# M3.5 — Truy xuất chunk từ raw HTML

## Thay đổi chính

RAG không còn bị giới hạn ở trường `text` tóm tắt trong manifest trên máy đã
có raw snapshot. Pipeline mới thực hiện:

```text
Latest immutable snapshot
        ↓
Verify manifest hash + raw SHA-256 + byte length
        ↓
Extract FPT article-body
        ↓
Remove share/related/latest-news boundary
        ↓
Paragraph-aware chunks, tối đa 1.600 ký tự
        ↓
TemporalDocument với available_at của nguồn
        ↓
SQL time gate trước BM25
```

Ba trang FPT hiện tạo 15 chunk, mỗi nguồn tạo 5 chunk. Nội dung “Tin Mới Nhất”
trên trang hiện tại bị loại trước khi chunking. Điều này rất quan trọng vì các
tin liên quan năm 2026 nằm trong cùng HTML với bài năm 2024 và sẽ gây leakage
nếu chỉ chuyển toàn bộ trang thành text.

## Bất biến dữ liệu

`build_raw_snapshot_corpus` chỉ đọc snapshot mới nhất của đúng
`(document_id, version)` và kiểm tra lại:

- hash bản ghi manifest;
- đường dẫn blob không thoát khỏi `data/raw`;
- số byte;
- SHA-256 của bytes trên đĩa;
- content validation đã được downloader chấp nhận;
- `retrieved_at` có timezone.

Blob bị sửa một byte hoặc metadata không còn khớp manifest sẽ làm cả lần dựng
corpus thất bại. Mỗi chunk kế thừa `event_time`, `available_at`, `source_url`
và bổ sung raw hash vào `availability_evidence`.

## Dashboard

Dashboard ưu tiên raw chunks khi đủ ba snapshot và hiển thị bảng audit gồm
retrieval time, validation, số chunk, kích thước và SHA-256. Trên máy chưa có
snapshot, dashboard vẫn chạy bằng ba summary nhưng hiện cảnh báo rõ ràng.

Các metric retrieval nay đếm chunk:

- Tổng chunk;
- Chunk đủ điều kiện tại `decision_at`;
- Chunk tương lai bị loại;
- trạng thái PiT audit.

Single LLM chỉ nhận hai chunk có điểm BM25 cao nhất và được giới hạn 700 token
đầu ra. Hai tham số được cố định trong `SingleAgentConfig` và hiển thị trên giao
diện để thí nghiệm có thể tái lập trên máy cá nhân.

## Giới hạn

Extractor hiện hỗ trợ cấu trúc HTML `article-body` của website FPT. Downloader
đã kiểm tra và lưu được PDF, nhưng bước trích xuất text PDF chưa được nối vào
corpus. Cấu trúc HTML của website có thể thay đổi, khi đó extractor phải dừng
với lỗi thay vì trả corpus rỗng.

## Cách trình bày khi bảo vệ

“Tôi không đưa toàn bộ HTML vào RAG vì một trang bài viết còn chứa tin liên
quan được cập nhật sau này. Tôi chỉ lấy article body, cắt tại ranh giới chia sẻ
và tin mới, rồi gắn từng chunk với available time của tài liệu gốc. Time gate
vẫn chạy trong SQL trước BM25.”
