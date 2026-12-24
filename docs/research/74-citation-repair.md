# 74. Dọn và sửa trích dẫn sau khi model trả lời (thăm dò)

## Vì sao làm

Tài liệu 73 thấy phần lớn nhận định còn bị gắn cờ sai số liệu có con số nằm ở một dòng khác mà model đã
đọc. Khi xem kỹ hơn, có hai nguyên nhân khác hẳn nhau:

1. **ID viết sai dạng.** Bản Instruct hay viết `/R2` hoặc `R2:5` thay vì `R2`. Bước kiểm của pipeline chỉ bỏ
   dấu ngoặc vuông, nên coi các ID này là không tồn tại: trích dẫn bị tính là không hợp lệ, và con số bị
   tính là không có trong dòng được trích.
2. **Dẫn sai dòng thật.** Model viết đúng con số nhưng trích một dòng khác. Bản chính chủ yếu mắc lỗi này.

Vì vậy hai câu trước đây cần đính chính: "trích dẫn của bản Instruct kém hơn bản chính" (tài liệu 66) và
"phần lớn lỗi còn lại là dẫn sai dòng" khi nói về bản Instruct (tài liệu 73).

## Cách sửa

Hai bước tất định, chạy sau khi model trả lời, không gọi model. Câu chữ của nhận định không đổi.

- **Dọn ID:** lấy ID ra khỏi chuỗi (`/R2`, `R2:5` thành `R2`), chỉ khi ID đó có trong khối bằng chứng. Chuỗi
  không chứa ID nào có thật thì giữ nguyên và vẫn là trích dẫn không hợp lệ.
- **Sửa dòng trích:** nếu nhận định có số từ ba chữ số trở lên không nằm trong các dòng được trích, tìm
  bộ dòng khác nhỏ nhất (tối đa hai dòng) chứa đủ các số đó. Chỉ thêm khi có **đúng một** bộ như vậy. Có
  nhiều bộ, hoặc không có bộ nào, thì giữ nguyên trích dẫn và cờ. Trích dẫn cũ không bao giờ bị bỏ.
- Một số được coi là có trong dòng khi nó là phần đầu của một số trong dòng: 27.589 tỷ khớp
  27.589.123 triệu, còn 589 thì không.

## Quy tắc đặt trước

Viết và commit trước khi lập bảng chấm và trước khi đọc nội dung nhận định nào của tập test được sửa.
**Đã biết trước:** số nhận định bị gắn cờ ở từng nhánh, và rằng gần như mọi trích dẫn không hợp lệ là do sai
dạng ID. Cách sửa được nghĩ ra khi xem khoảng 25 nhận định validation của bản Instruct.

1. **Dữ liệu:** các run test 2025 đã niêm phong của bản chính, bản Instruct và v2.1. Không gọi model,
   không chọn cấu hình nào từ kết quả, và không kết quả đã khóa nào thay đổi.
2. **Dọn ID** được báo bằng số đếm. Để kiểm rằng ID lấy ra đúng là dòng model muốn trích, tính tỉ lệ nhận
   định sai dạng ID có đủ con số nằm trong dòng đó, so với tỉ lệ tương ứng ở các dòng còn lại.
3. **Sửa dòng trích** cần đọc nghĩa, vì con số có thể trùng ngẫu nhiên. Mọi nhận định được sửa của HAF và L2
   được chấm hai lần: với trích dẫn trước khi sửa (đã dọn ID) và sau khi sửa. Hai bản của một nhận định
   nằm ở hai phần khác nhau, do hai agent khác nhau đọc, và không agent nào được cho biết có hai bản.
4. **Nhãn AI**, cùng rubric với tài liệu 72 và 73: hai lượt chấm độc lập, agent thứ ba chấm mục hai lượt
   khác nhau.
5. **Thước đo chính:** trên các nhận định được sửa, tỉ lệ không có căn cứ sau khi sửa trừ trước khi sửa.
   Khoảng tin cậy 95% bằng bootstrap 2.000 lần theo khối tháng, seed 20261127.
   - **nên dùng:** cả khoảng nằm dưới 0, và tỉ lệ không có căn cứ sau khi sửa không cao hơn 34,4%, tức là
     nhận định được sửa đáng tin ít nhất như một nhận định bình thường ở tài liệu 72 (54/157);
   - **có lợi nhưng trích dẫn còn yếu:** cả khoảng nằm dưới 0 nhưng tỉ lệ sau khi sửa cao hơn 34,4%;
   - **chưa thấy lợi:** còn lại.
6. **Báo thêm, chỉ để mô tả:** số nhận định của từng nhánh, và mức giảm tính trên mọi nhận định của nhánh.

## Giới hạn biết trước

- Thêm một dòng bằng chứng khó làm nhận định kém căn cứ đi, nên chiều của kết quả gần như đoán được. Câu hỏi
  thật là bao nhiêu nhận định được sửa có căn cứ thật, vì vậy quy tắc có thêm ngưỡng 34,4%.
- Bước sửa chỉ chạm tới nhận định có số từ ba chữ số trở lên. Lỗi về nghĩa, chủ thể hoặc so sánh không đổi.
- Đây là việc làm sau khi đã xem kết quả test, nên chỉ là thăm dò. RQ3 giữ nguyên.
- Không cải thiện dự báo giá: hướng dự đoán không đổi ở bất kỳ mẫu nào.

## Lệnh

```powershell
.\run.ps1 final-citation-repair --sheet <các run, cách nhau dấu phẩy>
.\run.ps1 final-citation-repair --labels <run bảng> --first a.csv --second b.csv --third c.csv
.\run.ps1 final-citation-repair --evaluate <run nhãn>
```
