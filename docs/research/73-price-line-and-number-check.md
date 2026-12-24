# 73. Sửa dòng tóm tắt giá và bước kiểm số (thăm dò)

## Hai lỗi cần sửa

Cả hai lộ ra khi chấm nhãn ở tài liệu 72.

1. **Dòng tóm tắt giá thiếu số của VNINDEX.** Lời nhắc yêu cầu chuyên gia kỹ thuật so xu hướng và
   biến động của mã với VNINDEX, nhưng bằng chứng chỉ có một số của VNINDEX là lợi suất 20 phiên, và
   dòng chữ không nói đó là lợi suất. Model đọc số đó thành độ lệch chuẩn: 8 trong 12 nhận định so
   độ lệch chuẩn với VNINDEX không có căn cứ.
2. **Bước kiểm số gắn cờ nhầm vì năm.** Nó tìm con số trong phần thân đoạn trích, bỏ qua phần đầu dòng
   (loại tài liệu, năm, trang, ngày có tin) mà model cũng được đọc. 16 trong 17 lần gắn cờ nhầm là
   do năm.

Các tệp đã ghim và mọi kết quả đã khóa giữ nguyên. Bản sửa nằm trong mô-đun riêng.

## Bản sửa

**Dòng giá.** Phần của mã cổ phiếu giữ nguyên. VNINDEX có đủ bốn chỉ số có tên như mã cổ phiếu, tính từ
cùng dữ liệu tới phiên ra quyết định. Ví dụ phần cuối dòng:

- Cũ: `…; độ lệch chuẩn lợi suất ngày 20 phiên 1.08%; VNINDEX 20 phiên -1.07%`
- Mới: `…; độ lệch chuẩn lợi suất ngày 20 phiên 1.08%; VNINDEX: lợi suất 5 phiên 0.56%, 20 phiên -1.07%,
  60 phiên 4.48%, độ lệch chuẩn lợi suất ngày 20 phiên 0.47%`

**Bước kiểm số.** So con số của nhận định với toàn bộ dòng bằng chứng model đã nhận, gồm cả phần đầu
dòng. Cách này vẫn bắt được năm sai, khác với việc bỏ qua mọi số là năm.

## Quy tắc đặt trước cho dòng giá

Viết và commit trước lượt gọi model đầu tiên của bản sửa.

1. **Phạm vi:** nhánh HAF của bản Instruct trên 76 mẫu validation (7–12/2024). Không chạy trên test;
   chương trình từ chối tập test.
2. **So với:** sáu run validation đã niêm phong của bản Instruct, cùng model, cùng Ollama 0.40.24, cùng
   lời nhắc. Lượt gọi có nội dung giống hệt (chuyên gia cơ bản, chuyên gia tin tức) dùng lại câu trả
   lời đã lưu, nên hai bên chỉ khác ở nơi dòng giá đi tới.
3. **Chạy một lần.** Câu chữ của dòng mới không đổi sau khi commit. Chỉ chạy lại một tháng nếu máy
   ngắt giữa chừng, và ghi lại.
4. **Nhận định được chấm:** mọi nhận định của chuyên gia kỹ thuật, và mọi nhận định cuối cùng có dẫn
   dòng giá, của cả hai bên. Tất cả trộn vào một bảng, không ghi bên nào.
5. **Nhãn AI**, cùng rubric với tài liệu 72: hai agent Claude chấm độc lập, agent thứ ba chấm mục hai
   bên khác nhau. Agent thấy đúng dòng bằng chứng mà model đã thấy, và không được cho biết có hai
   phiên bản.
6. **Thước đo chính:** tỉ lệ nhận định không có căn cứ của chuyên gia kỹ thuật, bản sửa trừ bản cũ.
   Khoảng tin cậy 95% bằng bootstrap 2.000 lần theo khối tháng, seed 20261127.
   - **sửa có tác dụng:** cả khoảng nằm dưới 0;
   - **tệ hơn:** cả khoảng nằm trên 0;
   - **chưa kết luận:** còn lại.
7. **Báo thêm, chỉ để mô tả:** cùng phép tính theo khối mẫu; nhận định cuối cùng; số nhận định so biến
   động với VNINDEX; hướng dự đoán, Macro-F1 và balanced accuracy của HAF ở hai bên. Kết quả dự báo
   không được dùng để quyết định giữ hay bỏ bản sửa.

## Quy tắc cho bước kiểm số

Không gọi model. Tính lại cờ cũ và cờ mới trên:

- hai bảng đã có nhãn (tài liệu 71 và 72). Đã biết trước phần lớn cờ nhầm là do năm, nên kết quả ở
  đây chỉ xác nhận bản sửa chạy đúng, không phải bằng chứng mới;
- mọi nhánh trong các run test của bản chính, bản Instruct và v2, để biết các tỉ lệ sai số liệu đã báo
  cáo bị thổi lên bao nhiêu. Số đã báo cáo không bị thay; số mới ghi bên cạnh.

## Giới hạn biết trước

- Bản sửa đưa thêm độ lệch chuẩn của VNINDEX, nên một phép so sánh trước đây không kiểm được nay thành
  kiểm được. Đó là mục đích của bản sửa, nhưng cũng có nghĩa một phần mức giảm là đương nhiên.
- Lỗi được tìm thấy trên bản chính (Qwen3-4B-Thinking), còn phép đo chạy trên bản Instruct vì chỉ bản
  này có run nền trên bản Ollama cố định.
- Chỉ có sáu tháng, nên khoảng tin cậy theo khối tháng thô.
- Ngữ cảnh của model là 4.096 token. Ở bản cũ, 2 trong 76 lượt gọi quyết định đã vượt mức này. Dòng mới dài
  hơn một chút; số lượt vượt ở hai bên được báo cùng kết quả.
- Sửa nhận định về giá không có nghĩa là dự báo giá tốt hơn.

## Lệnh

```powershell
.\run.ps1 final-price-line --build <run Instruct>
.\run.ps1 final-price-line --replay <run>
.\run.ps1 final-price-line --sheet <các run, cách nhau dấu phẩy>
.\run.ps1 final-price-line --labels <run bảng> --first a.csv --second b.csv --third c.csv
.\run.ps1 final-price-line --evaluate <run nhãn>
.\run.ps1 final-number-check --runs <các run>
.\run.ps1 final-number-check --sheets <đánh giá tài liệu 71> <đánh giá tài liệu 72>
```
