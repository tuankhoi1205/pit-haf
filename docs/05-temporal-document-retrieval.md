# M3.1 — Temporal Document Store và Time-gated Retrieval

## Mục tiêu

Mô-đun này là viên gạch RAG đầu tiên của PiT-HAF. Nó trả lời câu hỏi:

> Nếu hệ thống ra quyết định tại thời điểm `t`, những tài liệu nào thực sự đã
> công khai và có thể được dùng tại `t`?

Đây chưa phải hệ nhiều agent và chưa gọi LLM. Nó tạo ranh giới thời gian mà
retriever, LLM và các agent ở các mốc sau bắt buộc phải đi qua.

## Hai mốc thời gian không được nhầm

- `event_time`: sự kiện kinh tế xảy ra hoặc kỳ báo cáo kết thúc.
- `available_at`: thời điểm tài liệu được công khai cho nhà đầu tư.

Ví dụ, quý II kết thúc ngày 30/06 nhưng báo cáo được công bố ngày 20/07. Một
quyết định ngày 30/06 không được dùng báo cáo đó. Lọc theo quý hoặc ngày sự
kiện sẽ gây look-ahead leakage; điều kiện đúng là:

```text
available_at <= decision_at
```

## Luồng xử lý

```text
Tài liệu + provenance + timestamp
              │
              ▼
      SQLite Temporal Store
              │
              ▼
 SQL time gate: available_at <= decision_at
              │
              ▼
      BM25 lexical ranking
              │
              ▼
 Kết quả + nguồn + thời gian + PiT audit
```

Điều kiện thời gian được áp dụng trong SQL trước BM25. Vì vậy tài liệu tương
lai không đi vào tập ứng viên của bộ xếp hạng.

## Schema tối thiểu

Mỗi phiên bản tài liệu có `document_id`, `version`, `ticker`, `title`, `text`,
`source`, `source_url`, `event_time`, `available_at`, `retrieved_at`,
`availability_evidence` và `content_hash`. Khóa `(document_id, version)` là bất biến: có thể thêm phiên
bản đính chính mới, nhưng không được ghi đè lịch sử cũ. Retriever chỉ xếp hạng
phiên bản mới nhất đã đủ điều kiện tại `decision_at`; phiên bản đính chính chưa
công bố không làm biến mất bản cũ trong một snapshot lịch sử.

## Input và output

Input của một lần truy xuất:

```python
store.retrieve(
    query="lợi nhuận tăng trưởng",
    ticker="FPT",
    decision_at=datetime(..., tzinfo=...),
    limit=5,
)
```

Output là `RetrievalAudit`, gồm kết quả đã xếp hạng và các số đếm:

- tổng tài liệu của mã;
- số tài liệu đủ điều kiện;
- số tài liệu tương lai bị loại;
- số phiên bản cũ đã được thay thế;
- câu điều kiện thời gian;
- trạng thái `passed`.

## Kiểm thử chống rò rỉ

Kiểm thử quan trọng nhất đưa vào một tài liệu tương lai chứa gần như toàn bộ
từ khóa của truy vấn. Tài liệu đó sẽ có điểm cao nếu được xếp hạng, nhưng phải
bị loại trước BM25. Chỉ tài liệu quá khứ được trả về.

Chạy:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_temporal_store.py -q
```

## Cách trình bày khi bảo vệ

“Tôi không dùng ngày kết thúc kỳ báo cáo để đại diện cho ngày nhà đầu tư biết
thông tin. Mỗi phiên bản tài liệu có `available_at`. Tại mỗi `decision_at`, tôi
lọc `available_at <= decision_at` ngay trong truy vấn dữ liệu rồi mới xếp hạng.
Tôi kiểm thử bằng cách chèn một tài liệu tương lai khớp truy vấn tốt hơn; hệ
thống vẫn loại tài liệu này. Do đó phần retriever không bị look-ahead leakage.”

## Phạm vi hiện tại

Dashboard đã chuyển sang manifest gồm ba bản tóm tắt có nguồn FPT chính thức.
Đây là corpus nhỏ để xác nhận đường dữ liệu thật. Mốc tiếp theo là tự động tải
và lưu raw snapshot, rồi mới nối LLM và các agent.
