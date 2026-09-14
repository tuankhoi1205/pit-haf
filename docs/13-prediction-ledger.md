# M3.9 — Prediction Ledger append-only

## Năm câu cần hiểu

### 1. Input là gì?

Ledger chỉ nhận một bundle đã chạy xong gồm `RetrievalAudit`, `SingleAgentRun`,
`VerificationReport` và `CriticAgentRun`. Dự báo có chân trời được khóa trong
prompt và metadata; mặc định hiện tại là năm phiên giao dịch.

### 2. Output là gì?

Mỗi lần chạy tạo một record SQLite chứa:

- query, ticker, `decision_at` và chân trời dự báo;
- toàn bộ kết quả retrieval top-k, nội dung chunk, nguồn, timestamp và hash;
- prompt, prompt hash, raw JSON và parsed output của agent phân tích;
- toàn bộ Evidence Verifier report;
- prompt, prompt hash, raw JSON, parsed output và finding của Critic;
- phán quyết cuối, trạng thái đủ điều kiện tạo tín hiệu và nhãn lợi suất
  `PENDING`.

### 3. Kiểm soát tương lai ở đâu?

Trước khi ghi, ledger tính lại verifier, kiểm tra cả ba PiT flag, đối chiếu
`decision_at`, evidence ID, forecast horizon và lineage giữa hai prompt. Evidence
có `available_at > decision_at` làm lần ghi thất bại.

Dự báo mặc định trả lời hướng tác động trong năm phiên giao dịch tiếp theo.
Chính sách thực thi được ghi trước là khớp sớm nhất tại giá mở cửa phiên kế tiếp;
nhãn sau này là lợi suất từ giá mở cửa đó đến giá đóng cửa sau chân trời đã khóa.

### 4. Lỗi nào được phát hiện?

- nội dung prompt không khớp SHA-256;
- raw JSON không khớp object đã parse;
- verifier report không thuộc đúng run;
- Critic không trỏ về prompt/evidence/horizon của agent phân tích;
- tài liệu tương lai lọt vào bundle;
- record bị sửa, chèn sai hash hoặc đứt chuỗi;
- trigger append-only trong database bị xóa.

SQLite transaction ghi mỗi record một cách nguyên tử. Trigger từ chối `UPDATE`
và `DELETE`; record mới chứa hash của record trước và SHA-256 của payload hiện
tại. API đọc chỉ trả dữ liệu sau khi kiểm tra toàn bộ chuỗi.

Ngoài các kiểm tra cứng trên, Critic được yêu cầu tạo finding
`horizon_mismatch` khi evidence dài hạn chưa hỗ trợ horizon ngắn. Đây là kiểm
tra ngữ nghĩa của LLM, không phải bảo đảm deterministic của ledger.

### 5. Cải tiến được đo thế nào?

Dashboard hiển thị số thứ tự record, trạng thái hash chain, tổng record và việc
run hiện tại có đủ điều kiện tạo tín hiệu hay không. Các phép đo sau có thể lấy
trực tiếp từ ledger: tỷ lệ Verifier PASS, tỷ lệ Critic ACCEPT/REVISE/REJECT,
latency, tỷ lệ leakage, calibration và lợi suất theo từng horizon.

## Quy tắc tạo tín hiệu

Ledger lưu cả `ACCEPT`, `REVISE` và `REJECT` để không che giấu lần chạy xấu.
Trạng thái `signal_eligible` chỉ là `true` khi:

```text
Evidence Verifier = PASS
AND Critic verdict = ACCEPT
```

M3.9 chưa tự tạo lệnh và chưa điền lợi suất tương lai. Mỗi record mới có
`label_status=PENDING`; outcome labeler ở mốc tiếp theo sẽ đọc giá Point-in-Time
và gắn nhãn mà không sửa record dự báo gốc.

## Giới hạn toàn vẹn

Ledger là append-only qua API và có khả năng phát hiện sửa đổi trong database.
Nó không chống được người có quyền hệ điều hành xóa hoặc thay toàn bộ file. Muốn
chứng minh lịch sử trước bên thứ ba, cần sao lưu định kỳ hoặc neo hash cuối sang
một vị trí độc lập. Vì vậy nên gọi cơ chế hiện tại là **tamper-evident**, không
tuyên bố bất biến tuyệt đối.

## Cách trình bày khi bảo vệ

“Mỗi dự báo được khóa chân trời năm phiên ngay trong prompt. Sau khi verifier và
Critic hoàn tất, tôi ghi toàn bộ provenance, evidence, prompt và output vào một
transaction SQLite chỉ cho phép append. Mỗi record nối hash với record trước,
nên sửa một record làm audit chain thất bại. Run bị Critic yêu cầu sửa vẫn được
lưu để đánh giá trung thực, nhưng không đủ điều kiện tạo tín hiệu.”
