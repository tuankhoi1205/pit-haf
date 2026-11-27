# 61 — Protocol thực nghiệm cuối v1.0 (đã khóa trước khi chạy test)

Ngày 27/11/2026. Bản này chốt các lựa chọn còn mở ở
[task contract](01-task-protocol.md) và [experiment matrix](04-experiments-metrics.md)
thành cấu hình máy đọc được `configs/final_protocol_v1_0.json`. Chủ dự án đã
xác nhận bốn quyết định thiết kế bên dưới. Hash của file cấu hình được ghi vào
mọi run cuối; đổi cấu hình là tạo protocol mới, không sửa lại sau khi xem test.

```powershell
& .\.venv312\Scripts\python.exe -X utf8 -m pytest tests/test_final_protocol.py -q
```

## Bốn quyết định đã xác nhận

| Quyết định | Lựa chọn | Lý do |
|---|---|---|
| Đơn vị mẫu | Mỗi mã một thời điểm quyết định ở **phiên cuối mỗi tháng**, 16:00 +07:00 | Corpus chỉ có 10/264 PDF có ngày công bố, nên không dựng được đủ mẫu theo sự kiện công bố |
| Chia tập | Phát triển 7/2023–6/2024, validation 7–12/2024, **test các quyết định năm 2025** | Qwen3 phát hành 4/2025; năm 2024 nhiều khả năng nằm trong dữ liệu huấn luyện của model |
| Universe | 13 mã: ACB, BID, DPM, FPT, GAS, HPG, MWG, PNJ, REE, SSI, TCB, VCB, VNM (7 nhóm ngành) | Chọn theo việc đã có báo cáo thường niên lớp chữ trong corpus, trước khi tính nhãn hay lợi suất |
| Cơ sở khả dụng | **Thu ngày công bố thật** từ trang quan hệ cổ đông/sàn, kèm ảnh chụp nguồn; khả dụng từ 00:00 ngày kế tiếp | Mở được strict cohort; tài liệu không có bằng chứng vẫn bị cách ly |

Lịch cho 30 tháng × 13 mã = **390 mẫu khung**, trong đó **156 mẫu test**. Phiên
quyết định lấy từ lịch phiên quan sát trong bảng giá đã ghim, không suy từ lịch.
Sample ID là `mã:phiên quyết định:protocol`. Một mẫu có cửa sổ nhãn chạm phiên
quyết định đầu tiên của tập sau bị purge; với nhịp hằng tháng và horizon 5 phiên,
quy tắc này được kiểm nhưng thường không kích hoạt.

## Nhãn, khả dụng và chính sách giao dịch

- Nhãn chính: `close(s4) / open(s0) − 1`, với s0 là phiên đầu tiên sau phiên quyết
  định; UP nếu > 0, còn lại DOWN. Giá thô VND từ một vendor đã ghim.
- Không có nhãn (giữ lý do, không bỏ mẫu): thiếu hoặc cách ly bar trong cửa sổ,
  không đủ 5 phiên, có ngày giao dịch không hưởng quyền trong cửa sổ, giá vào ≤ 0.
  Loại cửa sổ có sự kiện quyền tránh phải tự điều chỉnh giá.
- Horizon 1 và 20 phiên chỉ là robustness đã khóa trước.
- Báo cáo: khả dụng từ ngày kế tiếp sau ngày công bố có bằng chứng. Tin tức: dùng
  timestamp của nhà cung cấp (chưa xác minh) với cùng cận bảo thủ, được đưa vào
  run chính như bằng chứng bảo thủ; một robustness chạy lại chỉ với báo cáo.
- Cổng thời gian không kiểm soát kiến thức trong trọng số model; chọn test 2025
  chỉ giảm, không loại bỏ rủi ro này.
- Danh mục: long-only/tiền mặt; UP mở một suất 1/N tại open s0, thoát close s4;
  DOWN và ABSTAIN không mở lệnh. Cùng chi phí và engine cho mọi nhánh dự đoán.

## Ma trận cuối

| ID | Nhánh | Lượt gọi model tối đa/mẫu |
|---|---|---:|
| Q0 / Q2 | Buy & Hold bằng trọng số / VNINDEX (không có F1) | 0 |
| Q3 | Momentum 20 phiên | 0 |
| Q4 | Logistic trên đặc trưng giá, fit ở phát triển, ngưỡng ở validation | 0 |
| L0 | LLM không truy xuất | 1 |
| L1 | RAG lexical đã qua cổng thời gian | 1 |
| L2 | PiT single-agent: đoạn văn, công cụ dòng BCTC, tóm tắt giá | 2 |
| HAF | PiT-HAF: chuyên gia cơ bản/tin tức/kỹ thuật → verifier → risk → tổng hợp | 6 |
| A5 / A7 | HAF bỏ verifier / bỏ công cụ dòng BCTC | 5 / 6 |
| D2 | RAG **không cổng** trên toàn corpus — chỉ chẩn đoán rò rỉ, không là dự báo hợp lệ | 1 |

L2 cũng là ablation bỏ phân cấp (A4). Model Qwen3:4b qua Ollama, digest ghim ở
lượt validation đầu, temperature 0, seed 42, không thinking, context 4.096,
tối đa 512 token đầu ra, không retry.

**Ngoài ma trận chính (ghi là giới hạn):** đồ thị thời gian và ngữ cảnh doanh
nghiệp cùng ngành (A1–A3), memory (A6), che danh tính (D3), counterfactual (D4)
và các baseline ngoài như MASTER/CARAG/TradingAgents. Đây là phần chưa kịp hiện
thực đầu-cuối, không phải đã chạy với kết quả âm.

## Endpoint chính và thống kê

| RQ | So sánh | Metric | Tập |
|---|---|---|---|
| RQ1 | D2 vs L1 | Tỷ lệ bằng chứng tương lai agent thực sự nhìn thấy | test |
| RQ2 | HAF vs L2 | Macro-F1 trên tập mẫu cả hai cùng trả lời | test |
| RQ3 | HAF vs A5 | Tỷ lệ nhận định không có căn cứ, trên tập con người chấm | test |

Khoảng tin cậy 95% bằng bootstrap 2.000 lần, đơn vị lấy mẫu là block tháng quyết
định (gồm mọi mã và mọi nhánh), seed cố định; Holm cho ba endpoint chính. Khoảng
chứa 0 được báo là chưa kết luận, không phải tương đương. Metric phụ gồm coverage,
MCC, balanced accuracy, citation validity, lỗi số liệu, lợi nhuận ròng, Sharpe,
drawdown, turnover, độ trễ, số lượt gọi và lỗi.

Nhãn người: chủ dự án là người chấm duy nhất, chấm nhận định từ một mẫu ngẫu nhiên
báo cáo test được chọn trước khi đọc đầu ra; chấm lại 20% sau một khoảng nghỉ và
báo tỷ lệ trùng khớp thô, không gọi là đồng thuận giữa nhiều người chấm.

## Khóa test

Mỗi nhánh chạy test một lần sau khi hash protocol và cấu hình nhánh được ghi.
Chạy lại vì sự cố là run mới có lý do; run cũ và lỗi được giữ. Cấm sửa prompt,
quy tắc, ngưỡng hoặc mẫu sau khi xem đầu ra test, và cấm chọn run tốt nhất.

## Điều kiện dữ liệu trước khi chạy

- Bảng giá một vendor cho 13 mã và VNINDEX từ 6/2023 đến 1/2026, cùng danh mục
  sự kiện quyền để xác định cửa sổ không có nhãn.
- Ngày công bố có bằng chứng cho báo cáo thường niên/BCTC năm của universe.
- Corpus còn thiếu báo cáo thường niên các năm trước 2024 của ACB, BID, VCB và một
  số năm của GAS, MWG, PNJ; khi chưa bổ sung, mẫu phát triển của các mã này chỉ có
  tin tức làm bằng chứng và điều đó được báo cáo theo từng mã.
