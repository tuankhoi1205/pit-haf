# 71. Đề xuất P3: cho model kiểm nghĩa của nhận định (thăm dò)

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
