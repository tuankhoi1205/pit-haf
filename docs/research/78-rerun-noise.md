# 78. Chạy lại thì câu trả lời đổi bao nhiêu (đo trên development và validation)

## Tính chất

Đây là một phép đo, không phải một cải tiến. Không lời nhắc, cấu hình, model hay kết quả đã khóa nào đổi. Phép đo không
đọc nhãn, không tính độ chính xác và không chạy trên test. Tài liệu 04 đã định lặp suy luận để đo dao động; pipeline cuối
chưa làm việc đó.

## Vì sao làm

Tài liệu 75 thấy hai điều:

- Chạy lại nhánh HAF của bản chính trên 29 mẫu validation làm 8 mẫu đổi hướng dự đoán so với run đã khóa.
- Một yêu cầu giống hệt, cùng Ollama 0.40.24, temperature 0 và seed 42, được trả lời hai lần (trước và sau khi máy
  khởi động lại) và cho hai câu trả lời khác nhau.

Mọi so sánh trong các tài liệu 66, 70, 73, 75 và 77 đều đặt một lần chạy cạnh một lần chạy khác. Khoảng tin cậy
bootstrap ở đó đo dao động giữa các tháng, không đo dao động giữa hai lần chạy. Nếu chỉ chạy lại cũng đổi nhiều quyết
định thì các khác biệt nhỏ phải được đọc dè dặt hơn.

## Giả thuyết về nguyên nhân

Nhật ký của bản Ollama 0.40.24 đóng băng (bốn lần khởi động máy chủ, 12 lần nạp model, tính tới 15:00 UTC ngày
24/12/2026) cho thấy:

- **Máy chủ giữ lại lời nhắc cũ.** Dòng nhật ký ghi bộ nhớ đệm lời nhắc được bật, giới hạn 8.192 MiB. Với mỗi yêu cầu
  mới, máy chủ tìm lời nhắc cũ có phần đầu trùng dài nhất và chỉ tính tiếp phần còn lại.
- **Gần như mọi yêu cầu đều bắt đầu từ một phần đầu đã lưu:** 4.061 trong 4.073 yêu cầu, thường là 107 đến 184 token,
  dài nhất 1.364 token. Chỉ 12 yêu cầu bắt đầu từ bộ nhớ đệm rỗng, đúng bằng số lần nạp model.
- **Cặp câu trả lời khác nhau ở tài liệu 75 khớp với điều này.** Trước khi máy khởi động lại, yêu cầu đó bắt đầu từ
  109 token đã lưu; sau khi khởi động lại, nó bắt đầu từ bộ nhớ đệm rỗng.
- **Số lớp chạy trên GPU không đổi:** 26 trong 37 lớp ở cả 12 lần nạp, nên đây không phải nguyên nhân.

Tài liệu của llama.cpp ghi rằng việc dùng lại bộ nhớ đệm của yêu cầu trước có thể làm kết quả không tất định, vì phép
tính không bảo đảm giống nhau từng bit khi lời nhắc được chia lô khác nhau; tùy chọn này bật sẵn
([README của llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md), mục
`cache_prompt`, đọc ngày 24/12/2026).

Nếu giả thuyết đúng thì câu trả lời phụ thuộc vào những gì máy chủ đã trả lời trước đó ("lịch sử"), và hai lần chạy
cùng lịch sử phải cho cùng câu trả lời. Đây mới là giả thuyết: nhật ký cho thấy hai lần chạy khác nhau về bộ nhớ đệm,
chưa cho thấy đó là lý do câu trả lời khác.

## Quy tắc đặt trước

Viết và commit trước khi chạy model.

1. **Giữ nguyên mọi thứ:** cùng lệnh, cùng cấu hình, cùng bộ lời nhắc, cùng model, cùng bản Ollama 0.40.24 đóng băng.
   Chỉ development và validation; mã từ chối run của tập test.
2. **"Nguội"** nghĩa là model được gỡ khỏi máy chủ ngay trước lần chạy, nên yêu cầu đầu tiên bắt đầu từ bộ nhớ đệm
   rỗng. Nhật ký máy chủ được dùng để xác nhận điều này cho từng lần chạy.
3. **Phần A, bản chính, chỉ nhánh HAF, 29 mẫu validation của tài liệu 75** (lệnh phía cũ của tài liệu 75):
   - Lượt 0 là các run đã có của tài liệu 75. Tháng 7/2024 khi đó chạy nguội; tháng 8 đến 12/2024 chạy sau các yêu
     cầu khác.
   - Lượt 1: chạy lại cả sáu tháng, mỗi tháng nguội.
   - Lượt 2: chạy lại riêng tháng 7/2024 thêm một lần, nguội.
   - **Cùng lịch sử:** tháng 7/2024 của lượt 0, 1 và 2, so từng đôi (5 mẫu, 29 yêu cầu).
   - **Khác lịch sử:** tháng 8 đến 12/2024, lượt 0 so với lượt 1 (24 mẫu).
4. **Phần B, bản Instruct, đủ bốn nhánh:**
   - **Cùng lịch sử:** tháng 5/2024 của development (13 mẫu). Run đã có là lần chạy đầu tiên sau khi máy chủ khởi
     động, tức là nguội; chạy lại một lần, nguội.
   - **Khác lịch sử:** tháng 7/2024 của validation (13 mẫu). Run đã có chạy sau tháng 5/2024; chạy lại một lần, nguội.
5. **Thước đo, không đọc nhãn:**
   - số yêu cầu xuất hiện ở cả hai lần chạy, và trong đó bao nhiêu yêu cầu có cùng câu trả lời (cùng trạng thái và
     cùng nội dung sau khi phân tích JSON);
   - số mẫu được trả lời giống nhau từ lượt gọi đầu tới lượt gọi cuối;
   - theo từng nhánh, số mẫu có cùng hướng dự đoán cuối, và phân bố hướng của mỗi lần chạy.
6. **Cách đọc:**
   - **"Cùng lịch sử thì lặp lại được"** với một model nếu ở mọi cặp cùng lịch sử của model đó, mọi yêu cầu chung có
     cùng câu trả lời. Chỉ cần một yêu cầu khác là kết luận **"không lặp lại được ngay cả khi cùng lịch sử"**.
   - Các con số của cặp khác lịch sử được báo như mức dao động khi chạy lại. Không có ngưỡng và không có kiểm định.
   - Không rút ra kết luận nào về độ chính xác.
7. **Mỗi bước chạy một lần.** Nếu máy tắt giữa chừng thì bước đó chạy lại từ đầu và việc này được ghi lại.
8. **Dùng kết quả:** ghi mức dao động vào phần đọc kết quả của các tài liệu 66, 70, 73, 75 và 77. Không kết quả đã
   khóa nào đổi.

## Giới hạn biết trước

- Cặp cùng lịch sử của bản chính chỉ có 5 mẫu.
- Phần A chỉ có nhánh HAF trên 29 mẫu của 5 công ty; phần B chỉ có hai tháng.
- "Khác lịch sử" ở đây là khác theo cách tình cờ (lần chạy trước đó là gì), không phải một mức được kiểm soát.
- Phép đo không tách được ảnh hưởng của phiên bản Ollama (0.40.21 so với 0.40.24). Chẩn đoán runtime đăng ký ở tài
  liệu 66 vẫn chưa làm.
- Một máy, một GPU. Mức dao động trên máy khác có thể khác.
- Nếu cặp cùng lịch sử lặp lại được, điều đó ủng hộ giả thuyết về bộ nhớ đệm nhưng không chứng minh nó là nguyên nhân
  duy nhất.

## Kết quả

Chưa chạy.

## Lệnh

```powershell
.\run.ps1 final-statement-units --build <run validation đã khóa của bản chính> --side base
.\run.ps1 final-pipeline-instruct --split development --months 2024-05
.\run.ps1 final-pipeline-instruct --split validation --months 2024-07
.\run.ps1 final-rerun-noise --pairs <run đã có>:<run chạy lại>,<...>:<...>
```
