# 71. Đề xuất P3: cho model kiểm nghĩa của nhận định (thăm dò)

> **Đọc cùng tài liệu 72.** Kiểm lại trên 157 nhận định mới, model chỉ tìm được 24/54 (44%) thay vì
> 20/28 (71%), Youden 0,25 thay vì 0,54. Chiều của kết quả lặp lại, độ lớn thì không.

## Tính chất của thí nghiệm

- **Đây là thí nghiệm thăm dò**, thiết kế sau khi kết quả test và nhãn RQ3 đã được đọc. Nó không
  thay kết quả đã khóa của RQ1, RQ2, RQ3 (tài liệu 64).
- **Phạm vi hẹp hơn P3 ở tài liệu 69.** P3 gốc là một tác tử phản biện dự đoán, phải chạy lại nhánh
  HAF. Ở đây chỉ hỏi một câu trước đó: model 4B chạy trên máy có nhận ra nhận định không có căn cứ
  hay không. Nếu không nhận ra được thì gắn nó vào HAF không có ích.
- **Nhãn đối chiếu là nhãn AI** do agent Claude chấm, không phải nhãn người (xem mục RQ3 ở tài liệu
  64). Kết quả đo mức khớp của model 4B với nhãn đó, không phải với sự thật đã được người xác nhận.

## Câu hỏi

Bước kiểm số có sẵn chỉ so chữ số, nên tìm được 9 trong 28 nhận định không có căn cứ và gắn cờ
nhầm 5 trong 70 nhận định có căn cứ (tài liệu 69). Một model đọc nghĩa của đoạn trích có tìm được
nhiều hơn mà không gắn cờ nhầm nhiều hơn tương ứng không?

## Cách làm

- **Model:** Qwen3-4B-Instruct-2507 trên bản Ollama 0.40.24 cố định, nhiệt độ 0, seed 42. Model này
  cùng họ với model đã viết ra các nhận định (Qwen3-4B-Thinking-2507).
- **Đầu vào:** mỗi lượt gọi gồm một nhận định và đúng phần bằng chứng mà người chấm đã thấy trong
  bảng chấm. Model trả một trong bốn nhãn của rubric. Nhận định bị **gắn cờ** khi model trả
  `contradicted` hoặc `insufficient`.
- **Hai lời nhắc ứng viên:** `direct` (chép đoạn gần nhất, nêu khác biệt, rồi kết luận) và `parts`
  (tách nhận định thành 1–3 sự kiện, xét từng sự kiện, rồi kết luận).
- **Bộ đối chứng để chọn lời nhắc, không dùng nhãn:** 30 nhận định của HAF rút từ 3 run phát triển
  (9/2023, 1/2024, 5/2024). Mỗi nhận định có thêm hai bản sai do cách tạo:
  - `swap`: ghép với bằng chứng của một mã khác;
  - `flip`: đảo chiều tăng/giảm, chỉ khi nhận định nói một chiều.

## Quy tắc đặt trước khi model đọc bảng chấm

Viết và commit trước lượt gọi đầu tiên của thí nghiệm này:

1. Hai lời nhắc trả lời toàn bộ bộ đối chứng. Điểm của một lời nhắc là trung bình tỉ lệ gắn cờ trên
   `swap` và `flip`, trừ tỉ lệ gắn cờ trên bản gốc. Lời nhắc có điểm cao hơn được dùng; bằng điểm
   thì dùng `direct`. Chương trình tự áp quy tắc này.
2. Lời nhắc được chọn đọc 98 nhận định **đúng một lần**. Không sửa lời nhắc sau đó, dù kết quả ra sao.
   Chương trình từ chối chạy lần thứ hai.
3. Lượt gọi hỏng không được gọi lại, và tính là không gắn cờ.
4. Thước đo chính là chỉ số Youden: tỉ lệ tìm được nhận định không có căn cứ trừ tỉ lệ gắn cờ nhầm.
   Khoảng tin cậy dùng bootstrap 2.000 lần theo khối tháng, seed 20261127.
5. Kết luận theo hai khoảng tin cậy 95%:
   - **dùng được:** Youden của model lớn hơn 0 và lớn hơn Youden của bước kiểm số;
   - **chỉ có tín hiệu:** lớn hơn 0 nhưng chưa chắc hơn bước kiểm số;
   - **không có tín hiệu:** còn lại.
6. Báo thêm, chỉ để mô tả: số nhận định tìm được trong 19 nhận định mà bước kiểm số bỏ sót, tỉ lệ
   không có căn cứ còn lại nếu bỏ các nhận định bị gắn cờ, và kết quả khi dùng cả hai bước.

## Kết quả

Chạy ngày 23/12/2026, sau khi quy tắc đã commit (`f8add4e`). Không lượt gọi nào hỏng.

**Chọn lời nhắc trên bộ đối chứng** (run `20261223T163722Z-0d56445e`, 148 lượt gọi):

| Tỉ lệ gắn cờ | `direct` | `parts` |
|---|---:|---:|
| Bản gốc (30) | 50% | 30% |
| Ghép bằng chứng của mã khác (30) | 100% | 100% |
| Đảo chiều tăng/giảm (14) | 100% | 93% |
| Điểm | 0,50 | 0,66 |

Quy tắc 1 chọn `parts`.

**Đọc bảng chấm, đúng một lần** (run `20261223T165457Z-27c46d82`, đánh giá
`20261223T171503Z-f4548435`):

| | Bước kiểm số có sẵn | Model kiểm nghĩa | Gắn cờ nếu một trong hai |
|---|---:|---:|---:|
| Tìm được, trong 28 không có căn cứ | 9 (32%) | 20 (71%) | 20 (71%) |
| Gắn cờ nhầm, trong 70 có căn cứ | 5 (7%) | 12 (17%) | 16 (23%) |
| Youden | 0,25 | 0,54 | 0,49 |
| Không có căn cứ còn lại nếu bỏ mục bị gắn cờ (ban đầu 28,6%) | 22,6% | 12,1% | 12,9% |

- **Youden của model:** 0,54, khoảng [0,40; 0,71].
- **Model trừ bước kiểm số:** +0,29, khoảng [0,08; 0,52], p = 0,006.
- **Kết luận theo quy tắc 5: dùng được.** Đây là đề xuất đầu tiên trong tài liệu 69 đạt quy tắc đặt
  trước của nó.
- Trong 19 nhận định bước kiểm số bỏ sót, model tìm được 11. Mọi nhận định không có căn cứ mà bước
  kiểm số tìm được thì model cũng tìm được, nên dùng cả hai chỉ thêm gắn cờ nhầm.

## Lỗi còn lại (xem sau khi có kết quả, chỉ để mô tả)

- **8 nhận định bỏ sót:**
  - Ba mục là cùng một lỗi của FPT: đoạn trích bị cắt đầu, còn "ặt ròng … tăng 56,3%" (tiền mặt
    ròng), và model đọc thành lợi nhuận ròng.
  - Ba mục gán sai chủ thể: lợi nhuận của công ty con thành của BIDV, REE thành REE M&E, dòng vốn
    rút khỏi quỹ cổ phiếu thành ảnh hưởng tới ACB.
  - Hai mục dựa trên đoạn trích bị cắt nên không rõ chủ thể hoặc chỉ tiêu.
- **12 nhận định bị gắn cờ nhầm:** 7 mục có con số hoặc sự kiện đúng, nhưng model coi vế diễn giải đi
  kèm ("cho thấy khả năng tự chủ tài chính") là thiếu bằng chứng, dù lời nhắc bảo chỉ xét phần sự
  kiện. Ít nhất một mục (C044) đáng để người xem lại: model nêu rằng bằng chứng nói lợi nhuận
  trước thuế vượt kế hoạch, còn nhận định nói lợi nhuận sau thuế. Nhãn không bị sửa theo kết quả
  này.

## Cách đọc

- **Kết quả nói về nhận định, không nói về dự báo giá.** Bỏ nhận định sai không làm hướng UP/DOWN đúng
  hơn; balanced accuracy của các nhánh không đổi vì thí nghiệm này không chạy lại nhánh nào.
- **RQ3 không đổi.** RQ3 so HAF với A5. Nếu lọc cả hai nhánh bằng bước này, tỉ lệ không có căn cứ
  giảm từ 27,8% (25/90) xuống 12,5% (8/64) ở HAF và 12,9% (8/62) ở A5. Đổi lại, 1 trong 30 mẫu của
  HAF và 3 trong 30 mẫu của A5 không còn nhận định nào.
- **Chi phí:** một lượt gọi cho mỗi nhận định, trung vị khoảng 10 giây trên máy này.
- **Cần kiểm lại trước khi dựa vào.** Nhãn là nhãn AI, bảng chỉ có 28 nhận định không có căn cứ (vài
  mục gần như trùng nhau), và chính bảng này đã gợi ra ý tưởng. Bước kiểm chứng hợp lý tiếp theo là
  giữ nguyên lời nhắc và đo trên nhận định mới, tốt nhất là có nhãn người.

## Giới hạn biết trước

- Bảng có 98 nhận định từ 30 mẫu, trong đó 28 nhận định không có căn cứ, nên khoảng tin cậy sẽ rộng.
- Bộ đối chứng dễ hơn lỗi thật: bằng chứng của mã khác lộ rõ hơn một chi tiết bị diễn giải sai.
- Quy tắc được viết khi đã biết kết quả của bước kiểm số trên chính bảng này.

## Lệnh

```powershell
.\run.ps1 final-claim-check --controls
.\run.ps1 final-claim-check --sheet <run đối chứng>
.\run.ps1 final-claim-check --evaluate <run bảng chấm>
```
