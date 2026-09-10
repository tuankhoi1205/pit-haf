# M3.3 — Single LLM trên bằng chứng Point-in-Time

## Mục tiêu

Mốc này nối một model Ollama vào kết quả Time-gated Retrieval. Đây là
single-agent PiT-RAG đầu tiên, dùng làm nền để sau này đo lợi ích của kiến trúc
nhiều agent.

```text
Query + decision_at
        ↓
Temporal retrieval: available_at <= decision_at
        ↓
Eligible evidence JSON
        ↓
Single LLM, temperature=0, seed=42
        ↓
Structured analysis + checked citations
```

## Model mặc định

Model mặc định là `qwen3:4b-instruct-2507-q4_K_M`. Bản Q4 khoảng 2,6 GB phù
hợp hơn với máy có RTX 3050 Laptop 4 GB và 16 GB RAM so với các model 8B trở
lên. Model là dependency có thể thay thế; kiến trúc và schema không phụ thuộc
riêng Qwen. Lần chạy trên máy khóa ngữ cảnh ở 4.096 token; Ollama nạp khoảng
2,35 GB vào VRAM theo API `/api/ps`.

## Hợp đồng đầu ra

Ollama nhận JSON Schema của `GroundedAnalysis` và phải trả về:

- `stance`: positive, neutral, negative hoặc insufficient_evidence;
- `confidence`: từ 0 đến 1;
- `summary`;
- tối đa năm động lực;
- tối đa năm rủi ro;
- citation gồm `document_id` và claim.

Cả sáu trường đều bắt buộc phải xuất hiện trong JSON. Danh sách có thể rỗng
khi phù hợp, nhưng stance có hướng không được có danh sách citation rỗng.

Một nhận định có hướng phải có citation. Sau khi parse bằng Pydantic, hệ thống
kiểm tra mọi `document_id` có nằm trong tập bằng chứng đủ điều kiện hay không.
Citation tới tài liệu tương lai hoặc tài liệu không được truy xuất sẽ làm cả
lần chạy thất bại.

## Biên an toàn trước LLM

Trước khi tạo prompt, `run_single_agent` kiểm tra:

1. Retrieval audit phải PASS.
2. Phải có ít nhất một bằng chứng.
3. Mọi `available_at` phải nhỏ hơn hoặc bằng `decision_at`.
4. Prompt chỉ được dựng từ `retrieval.results`.

Kiểm thử chèn tài liệu `future-secret` vào store. Tài liệu này bị time gate
loại và cả ID lẫn nội dung của nó đều không xuất hiện trong prompt gửi LLM.

## Dữ liệu tái lập

Mỗi lần chạy trả về model, decision time, evidence IDs, latency, raw JSON,
prompt và SHA-256 của prompt. Dashboard hiển thị prompt hash cùng trạng thái
PiT để phục vụ audit. Bước prediction ledger sau này sẽ lưu các trường này theo
cơ chế append-only.

## Giới hạn còn lại

PiT gate kiểm soát context bên ngoài nhưng không xóa tri thức tương lai đã nằm
trong trọng số của model. System prompt yêu cầu model chỉ dùng evidence, nhưng
đây không phải bằng chứng rằng parametric knowledge đã sạch. Thí nghiệm khóa
cần entity masking, câu hỏi sau knowledge cutoff và phép so sánh với LLM-only.

## Cách trình bày khi bảo vệ

“Retriever là biên cưỡng chế dữ liệu; LLM không tự chọn tài liệu. Tôi ép đầu ra
theo JSON Schema và xác thực lại citation sau khi sinh. Do đó một citation lạ
không chỉ bị cảnh báo mà khiến lần chạy không hợp lệ. Tuy vậy tôi vẫn tách rò
rỉ context khỏi rò rỉ trong trọng số model và đánh giá chúng riêng.”
