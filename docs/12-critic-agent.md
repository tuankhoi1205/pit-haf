# M3.8 — Critic Agent có ranh giới Point-in-Time

## Năm câu cần hiểu

### 1. Input là gì?

Critic nhận ba artifact của cùng một lần chạy: `SingleAgentRun`,
`VerificationReport` và `RetrievalAudit`. Nó đọc lại đúng các evidence ID đã
được gửi cho agent phân tích, không tự tìm tài liệu mới.

### 2. Output là gì?

Output có phán quyết `ACCEPT`, `REVISE` hoặc `REJECT`, stance và confidence đề
xuất, phần tóm tắt cùng tối đa hai finding. Mỗi finding ghi loại lỗi, mức độ,
kết luận đang bị xét, lời phản biện và một hoặc hai evidence ID.

### 3. Kiểm soát tương lai ở đâu?

Trước khi gọi model lần hai, runner tự tính lại Evidence Verifier và yêu cầu
kết quả phải giống report đầu vào. Critic bị chặn nếu verifier `FAIL`, PiT
boundary không đạt, evidence ID không nằm trong retrieval, hoặc một evidence có
`available_at > decision_at`. Prompt chỉ được dựng từ `run.evidence_ids`.

### 4. Lỗi nào được phát hiện?

Critic được giao bốn loại phản biện ngữ nghĩa:

- `unsupported_inference`: kết luận đi xa hơn nội dung nguồn;
- `contradiction`: kết luận mâu thuẫn với evidence;
- `missing_risk`: bỏ qua rủi ro có trong evidence;
- `overconfidence`: confidence cao hơn mức corpus nhỏ có thể hỗ trợ.
- `horizon_mismatch`: bằng chứng dài hạn chưa hỗ trợ dự báo ở chân trời ngắn.

Mọi finding phải citation vào evidence gốc. Citation lạ làm cả critic run thất
bại. Confidence đề xuất không được cao hơn confidence của phân tích ban đầu.
`ACCEPT` phải giữ nguyên stance và confidence, đồng thời không được có finding.
`REVISE` phải có finding nhưng có thể giữ stance/confidence nếu phần cần sửa là
lập luận hoặc cách diễn đạt; confidence không bao giờ được tăng. `REJECT` phải
có finding và đề xuất `insufficient_evidence`.

### 5. Cải tiến được đo thế nào?

Các metric đầu tiên là tỷ lệ `ACCEPT/REVISE/REJECT`, số warning/critical
finding, tỷ lệ đổi stance, mức giảm confidence và tỷ lệ critic run vượt PiT
boundary. Khi có tập gắn nhãn thủ công, cần đo precision/recall của finding và
mức đồng thuận với chuyên gia.

## Luồng hiện tại

```text
PiT evidence
    ↓
Single LLM analysis
    ↓
Deterministic Evidence Verifier
    ↓ chỉ khi boundary không FAIL
Critic LLM: temperature=0, seed=42, JSON Schema
    ↓
ACCEPT / REVISE / REJECT + evidence-linked findings
```

Critic dùng cùng model `qwen3:4b-instruct-2507-q4_K_M` với agent phân tích để
chạy tuần tự trên GPU 4 GB. Critic có ngân sách 1.000 token, tóm tắt tối đa hai
câu và tối đa hai finding để tránh JSON bị cắt giữa chừng. Hai vai trò có system
prompt, prompt hash và output schema riêng, nhưng dùng cùng trọng số nên lỗi có
thể tương quan. Đây là hạn chế cần ghi trong luận văn; thí nghiệm sau có thể so
với model critic khác hoặc nhãn của con người.

## Cách trình bày khi bảo vệ

“Evidence Verifier kiểm tra các lỗi xác định như ID, thời gian, số liệu và mức
khớp từ khóa. Sau đó Critic Agent đọc lại đúng evidence cũ để kiểm tra phần ngữ
nghĩa: suy diễn quá mức, mâu thuẫn, rủi ro bỏ sót và confidence. Critic không
được truy xuất thêm và mọi finding phải dẫn nguồn thuộc prompt ban đầu. Tôi vẫn
coi đây là một lớp phản biện có giới hạn vì hai vai trò hiện dùng cùng model.”

## Chưa có ở mốc này

Phán quyết của Critic chưa được lưu vào prediction ledger và chưa chuyển thành
tín hiệu giao dịch. Mốc kế tiếp sẽ ghi bất biến toàn bộ retrieval, hai prompt,
hai output, verifier report và thời điểm dự báo để chuẩn bị backtest.
