# 72. Kiểm lại P3 trên nhận định mới (thăm dò)

## Vì sao phải kiểm lại

Tài liệu 71 cho kết quả tốt: model 4B tìm được 20 trong 28 nhận định không có căn cứ, bước kiểm số
có sẵn tìm được 9. Nhưng chính 98 nhận định đó đã gợi ra ý tưởng, nên kết quả có thể đẹp hơn thực tế.
Thí nghiệm này giữ nguyên mọi thứ của tài liệu 71 và chỉ thay nhận định.

- **Vẫn là thăm dò**, thiết kế sau khi đã đọc test. Nó không thay kết quả đã khóa của RQ1, RQ2, RQ3.
- **Nhãn vẫn là nhãn AI** do agent Claude chấm, không phải nhãn người.

## Quy tắc đặt trước

Viết và commit trước khi rút bảng, trước khi chấm nhãn và trước lượt gọi model đầu tiên.

**Nhận định mới**

1. Nguồn là 12 run test đã niêm phong của bản chính, nhánh HAF và A5, giống bảng RQ3. Lấy mọi mẫu test
   có nhãn giá mà bảng RQ3 chưa dùng (119 mẫu), không rút ngẫu nhiên.
2. Các mẫu theo tháng của một mã hay lấy lại cùng đoạn trích, nên mẫu khác chưa chắc là nhận định mới.
   Vì vậy bỏ nhận định có câu chữ đã có trong bảng RQ3, và nhận định dẫn đoạn trích đã có trong bảng
   RQ3. Câu lặp lại trong bảng mới chỉ giữ một lần. Đếm thử theo câu chữ, không xem nhãn: 382 nhận
   định còn 157, thuộc 81 mẫu.

**Nhãn**

3. Mỗi nhận định do hai agent Claude chấm độc lập, cùng rubric và cùng lời hướng dẫn với lần chấm
   RQ3. Agent không biết nhánh, không thấy bước kiểm số, không thấy nhãn của agent kia.
4. Nhận định hai agent chấm khác nhau thì agent thứ ba chấm lại từ đầu, không được cho biết hai nhãn
   trước. Nhãn của agent thứ ba được dùng.
5. Nhãn niêm phong xong thì model mới được đọc bảng. Chương trình từ chối chạy model khi chưa có nhãn
   đã niêm phong. Nhãn không bị sửa sau đó.

**Model và cách tính**

6. Giữ nguyên lời nhắc `parts`, model, bản Ollama 0.40.24 và thiết lập của tài liệu 71. Chương trình
   so mã băm của lời nhắc trước khi chạy.
7. Model đọc bảng **đúng một lần**. Lượt gọi hỏng không gọi lại và tính là không gắn cờ.
8. Thước đo chính, bootstrap và ba mức kết luận giữ như tài liệu 71:
   - **lặp lại được:** khoảng tin cậy 95% của Youden model và của hiệu (model trừ bước kiểm số) đều
     nằm trên 0;
   - **chỉ có tín hiệu:** Youden của model lớn hơn 0 nhưng chưa chắc hơn bước kiểm số;
   - **không lặp lại:** còn lại.
9. Báo thêm, chỉ để mô tả: độ khớp giữa hai agent, kết quả chỉ trên các nhận định hai agent chấm
   giống nhau, tỉ lệ không có căn cứ còn lại nếu bỏ mục bị gắn cờ.

## Giới hạn biết trước

- Bỏ đoạn trích đã thấy làm bảng mới nghiêng về các mã và tháng ít trùng (VCB và DPM nhiều nhất), nên
  tỉ lệ không có căn cứ ở đây không so trực tiếp được với tỉ lệ của RQ3.
- "Mới" nghĩa là khác câu chữ và khác đoạn trích. Hai bài báo vẫn có thể nói cùng một sự kiện.
- Người chấm và model kiểm đều là model ngôn ngữ, nên có thể cùng sai theo một kiểu. Chỉ nhãn người
  mới loại được khả năng này.

## Lệnh

```powershell
.\run.ps1 final-claim-replication --sheet
.\run.ps1 final-claim-replication --labels <run bảng> --first a.csv --second b.csv --third c.csv
.\run.ps1 final-claim-replication --read <run nhãn>
.\run.ps1 final-claim-replication --evaluate <run đọc>
```
