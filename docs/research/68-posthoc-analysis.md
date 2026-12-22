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
Lượt phân tích: `20261222T013155Z-0507f284`.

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
   (3/2025: 0; 10/2025: 0,08), và chỉ giảm rõ ở 9/2025 và 11/2025. Mô hình không đọc được các
   tháng thị trường đi xuống từ bằng chứng có trước thời điểm quyết định.
6. **Theo mã**, mỗi mã chỉ có khoảng 11–12 mẫu nên độ chính xác theo mã rất nhiễu; không rút ra
   kết luận theo mã.

Nhánh L0 không truy hồi từ chối trả lời ở cả 149 mẫu vì thiếu bằng chứng, đúng như thiết kế.

## Giới hạn

- Phân tích được chọn sau khi xem kết quả, nên dễ chỉ tìm thấy điều mình đã nghi; các khoảng tin
  cậy ở đây không được hiệu chỉnh cho nhiều phép so sánh.
- Chỉ 12 khối tháng; khoảng tin cậy bootstrap theo tháng rộng và có thể quá hẹp khi số khối ít.
- Bản Instruct sẽ được thêm vào bằng cùng lệnh sau khi chuỗi test của nó chạy xong và được đánh giá
  theo đăng ký (tài liệu 66). Phần đó cũng là thăm dò.
