# 68. Phân tích hậu kiểm (thăm dò, không phải chỉ tiêu đã đăng ký)

## Tính chất của tài liệu này

Mọi phân tích ở đây được **chọn sau khi đã xem kết quả tập test** của pipeline chính v1.4
(tài liệu 64). Đây là phân tích thăm dò để mô tả cách các nhánh hành xử. Nó **không phải chỉ tiêu
đã đăng ký**, không có hiệu chỉnh Holm, không thay đổi và không thay thế kết quả RQ1, RQ2, RQ3 đã
khoá. Không có lời nhắc, mô hình, ngưỡng hay cấu hình nào bị đổi; module chỉ đọc các lượt chạy đã
niêm phong.

## Cách làm

Module `src/pit_haf/research/final_posthoc.py` (kiểm thử: `tests/test_final_posthoc.py`):

- đọc các lượt chạy cuối cùng qua cùng bước kiểm niêm phong như bộ đánh giá; nhãn lấy từ bảng
  thị trường đã niêm phong; mẫu không có nhãn bị bỏ qua;
- với mỗi nhánh: tỉ lệ dự đoán UP trong các mẫu nhánh đó trả lời, so với tỉ lệ nhãn UP **trên chính
  các mẫu đó**; khoảng tin cậy 95% của hiệu số bằng bootstrap theo khối tháng (2000 lần, seed
  20261127, cùng hàm bootstrap của bộ đánh giá);
- cùng các tỉ lệ đó theo mã cổ phiếu và theo tháng; bảng nhầm lẫn giữ ABSTAIN là một lớp dự đoán;
  độ chính xác theo từng mức độ tự tin mô hình nêu ra; mức đồng thuận giữa các cặp nhánh (tỉ lệ
  cùng hướng và Cohen's kappa trên mẫu cả hai cùng trả lời); số lần từ chối trả lời theo lý do;
- ghi kết quả niêm phong vào `outputs/final-posthoc/<run>/` (không đưa lên GitHub).

Lệnh: `python -X utf8 -m pit_haf.research.final_posthoc --runs <12 lượt test của pipeline chính>`.
Lượt phân tích: `20261222T013155Z-0507f284` (pipeline chính), `20261222T102801Z-eee73660` (bản
Instruct, cùng lệnh với 12 lượt test của biến thể).

## Kết quả trên tập test của pipeline chính (149 mẫu, 12 tháng)

Tỉ lệ nhãn UP của cả tập test là 0,517.

| Nhánh | Số mẫu trả lời | Tỉ lệ dự đoán UP | Tỉ lệ nhãn UP (cùng mẫu) | Hiệu số | KTC 95% |
| --- | ---: | ---: | ---: | ---: | --- |
| L2 một tác tử PiT | 147 | 0,952 | 0,510 | +0,442 | [0,283; 0,608] |
| D2 RAG không lọc | 149 | 0,933 | 0,517 | +0,416 | [0,260; 0,581] |
| L1 RAG từ khoá | 139 | 0,892 | 0,518 | +0,374 | [0,217; 0,553] |
| HAF phân cấp | 129 | 0,783 | 0,519 | +0,264 | [0,063; 0,451] |
| A5 không kiểm chứng | 129 | 0,775 | 0,512 | +0,264 | [0,078; 0,443] |
| A7 không công cụ BCTC | 131 | 0,771 | 0,534 | +0,237 | [0,030; 0,433] |
| Q3 động lượng 20 phiên | 149 | 0,497 | 0,517 | −0,020 | [−0,247; 0,189] |
| L0 không truy hồi | 0 | – | – | – | – |

Điều thấy được:

1. **Mọi nhánh dùng mô hình ngôn ngữ đều nghiêng hẳn về UP**: hiệu số dương và khoảng tin cậy
   không chứa 0 ở cả sáu nhánh có trả lời. Nhánh quy tắc Q3 thì không lệch. Điều này giải thích một
   phần vì Macro-F1 của các nhánh LLM thấp dù độ chính xác thô không quá tệ: lớp DOWN gần như
   không được dự đoán (L2 chỉ 7 lần DOWN trên 147 câu trả lời, D2 10 lần).
2. **HAF và các bản cắt bỏ (A5, A7) lệch ít hơn L1, L2, D2**, chủ yếu vì chúng từ chối trả lời
   nhiều hơn (khoảng 20 mẫu, đa số do độ tự tin thấp) và nói DOWN nhiều hơn (28–30 lần). Nhưng
   khi nói DOWN thì phần lớn lại sai (HAF: 9 đúng trên 28), nên việc lệch ít hơn không biến thành
   phân loại tốt hơn.
3. **Độ tự tin nêu ra gần như không phân biệt được đúng và sai**: các nhánh dùng rất ít mức (0,70,
   0,75, 0,80, 0,85) và độ chính xác ở từng mức dao động quanh 0,3–0,67 mà không tăng đều theo mức.
   Điều này khớp với ECE và Brier ở tài liệu 64.
4. **HAF và L2 thường cùng hướng nhưng không vì cùng lý do**: cùng hướng ở 75,8% số mẫu cả hai trả
   lời, nhưng kappa ≈ −0,02, tức là mức đồng thuận này chỉ đến từ việc cả hai cùng nói UP gần như
   mọi lúc. Tương tự D2 và L1 (83,5%, kappa ≈ −0,01). Ngược lại A5 gần như trùng HAF (97,7%,
   kappa 0,93): bước kiểm chứng hầu như không đổi hướng dự đoán.
5. **Theo tháng**, tỉ lệ UP của HAF giữ ở mức cao (0,78–1,00) cả trong những tháng nhãn UP rất thấp
   (3/2025: 0; 10/2025: 0,08), và chỉ thấp hơn ở 9/2025 (0,43), 11/2025 (0,42) và 12/2025 (0,64). Mô hình không đọc được các
   tháng thị trường đi xuống từ bằng chứng có trước thời điểm quyết định.
6. **Theo mã**, mỗi mã chỉ có khoảng 11–12 mẫu nên độ chính xác theo mã rất nhiễu; không rút ra
   kết luận theo mã.

Nhánh L0 không truy hồi từ chối trả lời ở cả 149 mẫu vì thiếu bằng chứng, đúng như thiết kế.

## Kết quả trên tập test của bản Instruct (149 mẫu, 12 tháng)

Phần này được làm sau khi đã xem cả kết quả test của bản chính lẫn của biến thể (tài liệu 66). Biến
thể chỉ chạy bốn nhánh dưới đây.

| Nhánh | Số mẫu trả lời | Tỉ lệ dự đoán UP | Tỉ lệ nhãn UP (cùng mẫu) | Hiệu số | KTC 95% | Hiệu số ở bản chính |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| D2 RAG không lọc | 149 | 1,000 | 0,517 | +0,483 | [0,331; 0,645] | +0,416 |
| L1 RAG từ khoá | 149 | 0,913 | 0,517 | +0,396 | [0,240; 0,570] | +0,374 |
| L2 một tác tử PiT | 145 | 0,786 | 0,524 | +0,262 | [0,103; 0,425] | +0,442 |
| HAF phân cấp | 139 | 0,691 | 0,518 | +0,173 | [−0,015; 0,353] | +0,264 |

Hai cột hiệu số lấy trên các mẫu mà từng bản trả lời, nên không phải so sánh theo cặp và chênh lệch
giữa hai bản không được kiểm định ở đây.

1. **Lệch về UP vẫn có ở biến thể.** Ba nhánh L1, L2, D2 có khoảng tin cậy nằm trên 0. Ở HAF hiệu số
   vẫn dương nhưng khoảng chứa 0, nên với riêng HAF chưa kết luận được; điều đó không có nghĩa là
   HAF hết lệch.
2. **L2 và HAF nói DOWN nhiều hơn bản chính, nhưng không chính xác hơn hẳn khi nói DOWN.** L2 nói DOWN
   31 lần, đúng 17 (55%); HAF 43 lần, đúng 19 (44%). Tỉ lệ nhãn DOWN của cả tập là 48%. Macro-F1 cao
   hơn của biến thể (tài liệu 66) đi cùng với việc dự đoán đều hai lớp hơn, trong khi balanced
   accuracy vẫn quanh 0,5; phân tích này chưa cho thấy khả năng phân biệt hướng giá tốt hơn.
3. **Độ tự tin vẫn không phân biệt đúng sai.** HAF đúng 24/47 ở mức 0,65 và 11/24 ở mức 0,85. L2 đúng
   34/51 ở mức 0,85 nhưng chỉ 11/24 ở mức 0,90.
4. **HAF và L2 cùng hướng ở 71,1% số mẫu cả hai trả lời, kappa 0,25,** tức là có đồng thuận yếu ngoài
   phần do cùng nghiêng về UP (bản chính: kappa ≈ −0,02). D2 luôn nói UP nên kappa của nó với mọi
   nhánh bằng 0.
5. **Theo tháng,** ở 10/2025 (nhãn UP 0,08) L2 vẫn nói UP 85% và HAF 64%; ở 3/2025 (không có nhãn UP)
   là 50% và 67%. Hai nhánh này nghiêng về UP ít hơn bản chính trong hai tháng đó nhưng vẫn không
   nhận ra tháng giảm giá.
6. **Từ chối trả lời:** HAF 10 mẫu (4 mẫu ghi lý do xung đột chưa giải quyết, 6 mẫu ghi lý do "none"),
   L2 4 mẫu (đều "none"). Không mẫu nào ghi lý do độ tự tin thấp, khác với bản chính (HAF 19 mẫu).

Khác biệt giữa hai bản lẫn cả model và phiên bản Ollama, nên không quy được cho riêng model.

## Giới hạn

- Phân tích được chọn sau khi xem kết quả, nên dễ chỉ tìm thấy điều mình đã nghi; các khoảng tin
  cậy ở đây không được hiệu chỉnh cho nhiều phép so sánh.
- Chỉ 12 khối tháng; khoảng tin cậy bootstrap theo tháng rộng và có thể quá hẹp khi số khối ít.
- Phần bản Instruct cũng là thăm dò. So sánh đã đăng ký giữa hai bản nằm ở tài liệu 66, không phải ở
  đây.
