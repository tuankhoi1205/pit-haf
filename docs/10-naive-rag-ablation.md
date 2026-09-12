# M3.6 — Naive RAG làm đối chứng cho PiT-RAG

## Câu hỏi thí nghiệm

Time gate có thực sự thay đổi bằng chứng mà retriever trả về hay chỉ là một lớp
kiểm tra không ảnh hưởng kết quả?

Để trả lời, dashboard chạy hai retriever trên cùng raw corpus, câu truy vấn,
BM25 và giới hạn top 5:

| Phương pháp | Tập ứng viên trước BM25 |
|---|---|
| PiT-RAG | Chỉ chunk có `available_at <= decision_at` |
| Naive RAG | Mọi chunk của mã, không lọc thời gian |

Naive RAG là đối chứng có chủ đích và không được dùng làm đường phân tích an
toàn. Kiểu kết quả `NaiveRetrievalAudit` tách riêng khỏi `RetrievalAudit`, nên
không thể vô tình đưa nó qua hàm Single LLM vốn yêu cầu PiT audit phải PASS.

## Phép đo

Dashboard báo bốn số cho đối chứng:

- tổng số chunk mà Naive RAG nhìn thấy;
- số chunk tương lai đã được mở cho bộ xếp hạng;
- số chunk tương lai thực sự lọt vào top 5;
- trạng thái leakage audit.

Với corpus FPT hiện tại, truy vấn mặc định `lợi nhuận tăng trưởng AI data
center` và `decision_at=2024-04-15T16:00:00+07:00`:

| Kết quả | PiT-RAG | Naive RAG |
|---|---:|---:|
| Tổng chunk trong kho | 15 | 15 |
| Chunk được đưa vào BM25 | 10 | 15 |
| Chunk tương lai trong top 5 | 0 | 2 |
| Temporal audit | PASS | FAIL mong đợi |

Hai chunk tương lai của bài kết quả quý I công bố sau ngày quyết định lọt vào
top 5 của Naive RAG. PiT-RAG loại cả năm chunk của bài đó trước khi BM25 tính
điểm.

Không nên so sánh trực tiếp trị tuyệt đối của điểm BM25 giữa hai phương pháp.
IDF phụ thuộc tập ứng viên nên thay đổi khi time gate loại tài liệu. Chỉ số phù
hợp ở đây là thứ hạng, tỷ lệ giao nhau của top-k và số tài liệu tương lai lọt
vào kết quả.

## Cách trình bày khi bảo vệ

“Tôi xây một đối chứng chỉ khác PiT-RAG ở đúng một biến: bỏ điều kiện
`available_at <= decision_at`. Với truy vấn mặc định tại ngày 15/04/2024, đối
chứng đưa hai chunk của kết quả quý I chưa công bố vào top 5, trong khi PiT-RAG
đưa vào bằng không. Vì vậy time gate làm thay đổi bằng chứng đầu vào và ngăn
look-ahead leakage có thể đo được.”

## Giới hạn

Đây mới là ablation tại tầng retrieval. Hệ thống không gửi evidence bị rò rỉ
của Naive RAG vào LLM. So sánh tác động lên câu trả lời LLM cần một runner thí
nghiệm tách biệt, gắn nhãn rõ là time-unsafe và lưu toàn bộ prompt/output.
