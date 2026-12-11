# Chương 5. Thiết kế và kết quả thực nghiệm cuối

> Bản thảo nội dung ngày 30/11/2026, có hỗ trợ biên soạn của trợ lý.
> Các mục 5.1–5.6 mô tả thiết kế đã khóa trước khi có run validation hay test. Mục 5.7 chưa có
> kết quả: nó chỉ được viết sau khi mỗi nhánh chạy test đúng một lần.

## 5.1. Câu hỏi nghiên cứu

Thực nghiệm cuối kiểm ba câu hỏi, mỗi câu có một phép so sánh và một chỉ số chính:

| RQ | Câu hỏi | So sánh | Chỉ số chính |
|---|---|---|---|
| RQ1 | Cổng thời gian có chặn bằng chứng tương lai mà agent thực sự nhìn thấy không? | D2 (không cổng) và L1 (có cổng) | Tỷ lệ đoạn văn từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày |
| RQ2 | Phân cấp chuyên gia có dự báo hướng tốt hơn một agent đơn cùng quyền truy cập không? | HAF và L2 | Macro-F1 trên mẫu cả hai cùng trả lời |
| RQ3 | Verifier có giảm nhận định không có căn cứ không? | HAF và A5 (bỏ verifier) | Tỷ lệ nhận định không có căn cứ, do người chấm |

Cả ba được đo trên tập test. Khoảng tin cậy chứa 0 được báo là chưa kết luận, không phải tương
đương.

## 5.2. Mẫu, nhãn và chia tập

- **Đơn vị mẫu:** mỗi mã có một thời điểm quyết định lúc 16:00 +07:00 ở phiên cuối mỗi tháng.
- **Universe:** 13 mã thuộc 7 nhóm ngành. Mã được chọn theo việc đã có báo cáo thường niên lớp
  chữ trong corpus, trước khi tính nhãn hay lợi suất.
- **Cỡ mẫu:** 30 tháng từ 7/2023 tới 12/2025, tức 390 mẫu khung.
- **Chia tập:**
  - phát triển: 7/2023–6/2024;
  - validation: 7–12/2024;
  - test: các quyết định năm 2025.
- **Lý do chọn test là 2025:** model Qwen3 phát hành 4/2025, nên dữ liệu năm 2024 nhiều khả năng
  đã có trong dữ liệu huấn luyện.

Nhãn chính là `close(s4) / open(s0) − 1` trên giá thô của một vendor, với s0 là phiên đầu tiên
sau phiên quyết định. Nhãn là UP nếu dương, còn lại là DOWN. Mẫu không có nhãn được giữ cùng lý
do: thiếu hoặc cách ly bar, không đủ phiên, có ngày giao dịch không hưởng quyền trong cửa sổ,
hoặc giá vào không dương. Có 379/390 mẫu có nhãn: 154 mẫu phát triển, 76/78 mẫu validation và
149/156 mẫu test. Các mẫu thiếu nhãn đều có ngày giao dịch không hưởng quyền trong cửa sổ. Horizon
1 và 20 phiên là robustness đã khóa trước.

## 5.3. Cổng thời gian và bằng chứng

- **Báo cáo:** chỉ được đọc khi registry ngày công bố có `available_at` không muộn hơn thời điểm
  quyết định, và kỳ báo cáo không cũ quá hai năm.
- **Tin tức:** được đọc từ ngày kế tiếp sau ngày đăng của nhà cung cấp, trong 120 ngày gần nhất.
  Timestamp của nhà cung cấp chưa được xác minh độc lập. Vì vậy, một robustness chạy lại L1, D2,
  L2 và HAF chỉ với báo cáo.
- **Truy xuất:** BM25 chạy trên đúng tập đã qua cổng, nên thống kê xếp hạng cũng không dùng văn
  bản tương lai.
- **Nhánh D2:** dùng cùng nguồn của mã nhưng bỏ cổng. D2 chỉ để đo rò rỉ, không phải một dự báo
  hợp lệ.

Cổng thời gian chỉ kiểm soát dữ liệu hệ thống đưa cho model. Nó không kiểm soát kiến thức nằm
sẵn trong trọng số. Chọn năm 2025 làm test chỉ giảm, không loại bỏ, rủi ro này.

## 5.4. Các nhánh so sánh

| Nhánh | Mô tả | Lượt gọi tối đa |
|---|---|---:|
| Q0 / Q2 | Mua và giữ đều 13 mã / chỉ số giá VNINDEX (chỉ để so sánh danh mục) | 0 |
| Q3 | UP nếu lợi suất 20 phiên tới giá đóng cửa quyết định dương | 0 |
| Q4 | Logistic trên bốn đặc trưng giá, fit trên phát triển, ngưỡng chọn trên validation | 0 |
| L0 | LLM không có bằng chứng | 1 |
| L1 | 5 đoạn văn qua cổng | 1 |
| D2 | 5 đoạn văn không qua cổng (chẩn đoán) | 1 |
| L2 | Đoạn báo cáo, tin tức, dòng BCTC, tóm tắt giá → phân tích → quyết định | 2 |
| HAF | Chuyên gia cơ bản, tin tức, kỹ thuật → verifier → rủi ro → tổng hợp | 6 |
| A5 / A7 | HAF bỏ verifier / bỏ dòng BCTC | 5 / 6 |

Mọi nhánh LLM dùng Qwen3:4b qua Ollama với digest đã ghim, temperature 0, seed 42, không
thinking, ngữ cảnh 4.096 token, tối đa 512 token đầu ra và không retry. Đầu ra là JSON theo
lược đồ cố định.
- **Model:** tag này là Qwen3-4B-Thinking-2507, lượng tử Q4_K_M. Ngữ pháp JSON buộc model viết
  JSON ngay từ token đầu, nên không lượt gọi nào sinh phần suy luận.
- **Runtime:** validation và test chạy trên cùng Ollama 0.40.21. Đổi phiên bản runtime làm đổi
  văn bản đầu ra (tài liệu nghiên cứu 63).
- **Lưu và replay:** mọi request và phản hồi được lưu nguyên văn. Replay dựng lại từng mẫu từ dữ
  liệu đã niêm phong mà không gọi model.
- **Kiểm nhận định:** quy tắc tất định kiểm hai điều. Thứ nhất, ID được trích phải có trong bằng
  chứng đã đưa cho model. Thứ hai, mọi số có từ 3 chữ số trở lên phải có trong bằng chứng được
  trích.

## 5.5. Chỉ số và thống kê

- **Khoảng tin cậy:** bootstrap 2.000 lần theo khối tháng quyết định (mọi mã và mọi nhánh của
  tháng đi cùng nhau), seed 20261127, khoảng phân vị 95%.
- **Đa so sánh:** Holm trên ba endpoint chính.
- **Chỉ số phụ:**
  - coverage, MCC, balanced accuracy;
  - Brier và ECE của confidence;
  - citation validity, tỷ lệ nhận định có số không khớp;
  - độ trễ p50/p95, số lượt gọi, lỗi;
  - các chỉ số danh mục.

Chính sách danh mục là long-only với tiền mặt. UP mở một suất 1/N ở giá mở cửa s0 và đóng ở giá
đóng cửa s4. DOWN và ABSTAIN không mở lệnh. Mọi nhánh dự báo chịu cùng phí 15 bps mỗi chiều và 10
bps thuế bán. Các lựa chọn đo lường chi tiết nằm ở tài liệu nghiên cứu 64.

ABSTAIN không được tính là một lớp. Với RQ2, so sánh trên mẫu cả hai nhánh cùng trả lời để một
nhánh không thể trông tốt hơn chỉ nhờ từ chối mẫu khó; coverage được báo bên cạnh.

## 5.6. Những gì đã khóa trước test

| Thành phần | Trạng thái |
|---|---|
| Protocol, chia tập, universe, nhãn | Khóa ở `configs/final_protocol_v1_0.json` ngày 27/11/2026 |
| Bộ prompt | v1.4, chốt ngày 07/12/2026 trước validation; v1.1–v1.4 chỉ được sửa dựa trên tập phát triển |
| Lựa chọn đo lường phụ | `configs/final_evaluation_v1_2.json`, ghi trước mọi run validation |
| Mẫu nhãn người RQ3 | 30/149 mẫu test có nhãn, rút bằng seed cố định từ lịch và trạng thái nhãn, trước khi có đầu ra test |
| Robustness chỉ báo cáo | `configs/final_pipeline_reports_only_v1_0.json`, chỉ khác cấu hình chính ở tin tức và danh sách nhánh |
| Ngưỡng abstention, ngưỡng Q4 | Chọn trên validation theo quy tắc đã ghi |
| Khóa test | `configs/final_test_lock.json`, ghi ngày 11/12/2026 từ 6 run validation; runner từ chối tập test nếu hash cấu hình hoặc bộ prompt khác file khóa |

Mỗi nhánh chạy test đúng một lần. Nếu phải chạy lại vì sự cố, đó là một run mới có ghi lý do, và
run cũ cùng lỗi được giữ. Không được sửa prompt, quy tắc, ngưỡng hoặc mẫu sau khi xem đầu ra
test, và không được chọn run tốt nhất.

## 5.7. Kết quả

Chưa có. Mục này được viết sau khi chạy test và sau khi có nhãn người cho RQ3.

## 5.8. Các mối đe dọa đối với tính hợp lệ

- **Kiến thức trong trọng số:** cổng thời gian không kiểm soát được phần này; năm test sau ngày
  phát hành model chỉ giảm rủi ro.
- **Timestamp tin tức chưa xác minh:** có robustness chỉ với báo cáo.
- **Một vendor giá và 13 mã đang niêm yết:** kết quả không đại diện cho toàn thị trường và có
  thiên lệch sống sót.
- **Một người chấm:** chủ dự án là người chấm duy nhất cho RQ3. Chỉ báo tỷ lệ trùng khớp thô
  khi chấm lại 20% số dòng, không gọi là đồng thuận giữa nhiều người chấm.
- **Model nhỏ:** Qwen3:4b với ngữ cảnh 4.096 token giới hạn lượng bằng chứng mỗi lượt gọi. Kết
  quả không suy rộng cho model lớn hơn.
- **Model dùng khác chế độ huấn luyện:** bản Thinking chạy không suy luận. Kết quả không nói lên
  năng lực của model khi được suy luận.
- **Chi phí giao dịch chưa đầy đủ:** chưa có trượt giá, lô 100 cổ phiếu, thanh khoản hay biên độ
  trần/sàn.
- **Cỡ mẫu:** 12 khối tháng test cho khoảng tin cậy rộng. Một khác biệt nhỏ có thể không phân
  biệt được với 0.
