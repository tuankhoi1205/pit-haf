# M3.7 — Evidence Verifier

## Năm câu cần hiểu

### 1. Input là gì?

Verifier nhận `SingleAgentRun` và `RetrievalAudit` đã tạo ra run đó. Nó không tự
tìm thêm tài liệu và không gọi thêm LLM.

### 2. Output là gì?

Mỗi citation nhận một verdict `PASS`, `WEAK` hoặc `FAIL`. Báo cáo tổng hợp ghi
số citation theo từng loại, pass rate, trạng thái ranh giới PiT và các lỗi cấp
run.

### 3. Kiểm soát tương lai ở đâu?

Verifier so sánh `decision_at` của LLM run với retrieval audit, kiểm tra
`run.pit_passed`, `retrieval.passed` và xác nhận mọi evidence ID của LLM có
`available_at <= decision_at`.

### 4. Lỗi nào được phát hiện?

- citation ID không tồn tại trong retrieval;
- citation không thuộc tập evidence thực sự đã gửi cho LLM;
- tài liệu chưa khả dụng tại thời điểm quyết định;
- claim chứa con số không xuất hiện trong chunk;
- claim có tỷ lệ từ khóa nội dung khớp nguồn quá thấp;
- `decision_at` của run và retrieval không giống nhau.

### 5. Cải tiến được đo thế nào?

Các chỉ số đầu tiên là citation pass rate, số `WEAK`, số `FAIL` và tỷ lệ run có
PiT boundary PASS. Khi có tập đánh giá thủ công, có thể đo precision/recall của
verifier đối với citation được gắn nhãn supported/unsupported.

## Quy tắc verdict

Lỗi ID, thời gian hoặc số liệu làm citation `FAIL`. Nếu các kiểm tra cứng đạt,
tỷ lệ từ khóa nội dung từ 45% trở lên là `PASS`, từ 20% đến dưới 45% là `WEAK`,
và dưới 20% là `FAIL`. Ngưỡng nằm trong `EvidenceVerifierConfig` để khóa cấu
hình thí nghiệm.

Đây là kiểm tra lexical, không phải chứng minh ngữ nghĩa. Một paraphrase đúng
có thể bị đánh `WEAK`; một câu dùng nhiều từ giống nguồn vẫn có thể suy diễn sai.
Vì vậy `PASS` chỉ có nghĩa là vượt các guard deterministic hiện có. Critic Agent
ở mốc sau sẽ xử lý hỗ trợ ngữ nghĩa.

## Cách trình bày khi bảo vệ

“Tôi không tin ngay citation do LLM tạo. Một verifier deterministic kiểm tra
document ID, evidence set, thời gian, các con số và mức khớp từ khóa. Các lỗi
cứng chặn kết quả; trường hợp khớp một phần được đưa về WEAK để kiểm tra tiếp.
Verifier không dùng LLM nên cùng input luôn cho cùng audit output.”
