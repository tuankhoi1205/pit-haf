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

Chạy ngày 25 và 26/12/2026. Chín bước cho chín run mới trên bản Ollama 0.40.24 đóng băng: 450 lượt gọi, tất cả đúng
lược đồ, mọi run đều niêm phong và replay khớp. Nhật ký máy chủ xác nhận cả chín bước chạy nguội: mỗi bước có một lần
nạp model và yêu cầu đầu tiên bắt đầu từ bộ nhớ đệm rỗng. Các yêu cầu sau đó bắt đầu từ một phần đầu đã lưu (4 đến 184
token ở bản chính, 107 đến 624 token ở bản Instruct). Bốn phép so sánh đã đăng ký được niêm phong; một lần đếm lại độc
lập, không dùng mã đã đăng ký, cho cùng các con số.

| Phép so sánh | Số cặp run | Mẫu lặp lại trọn vẹn | Yêu cầu chung có cùng câu trả lời | Mẫu có cùng hướng cuối |
|---|---:|---:|---:|---:|
| Bản chính, cùng lịch sử (7/2024, ba lượt nguội so từng đôi) | 3 | 15/15 | 87/87 | HAF 15/15 |
| Bản chính, khác lịch sử (8 đến 12/2024, lượt 0 so với lượt 1) | 5 | 23/24 | 135/136 | HAF 23/24 |
| Bản Instruct, cùng lịch sử (5/2024) | 1 | 13/13 | 127/127 | L1, D2, L2, HAF: mỗi nhánh 13/13 |
| Bản Instruct, khác lịch sử (7/2024) | 1 | 12/13 | 125/126 | L1, D2, L2, HAF: mỗi nhánh 13/13 |

- Ở phép so sánh khác lịch sử của bản chính, mỗi bên có 139 yêu cầu và 136 yêu cầu xuất hiện ở cả hai. Ba yêu cầu còn
  lại khác nhau vì chúng mang theo câu trả lời đã đổi của cùng mẫu.
- Hướng của HAF ở phép so sánh đó: lượt 0 có UP 20, DOWN 2, ABSTAIN 2; lượt 1 có UP 19, DOWN 2, ABSTAIN 3.

### Đọc theo quy tắc 6

- **Bản chính: cùng lịch sử thì lặp lại được.** Ba lượt nguội của tháng 7/2024 cho cùng câu trả lời ở cả 87 yêu cầu
  chung của ba cặp.
- **Bản Instruct: cùng lịch sử thì lặp lại được.** Hai lượt nguội của tháng 5/2024 cho cùng câu trả lời ở cả 127 yêu
  cầu.
- **Mức dao động khi chạy lại với lịch sử khác:** ở bản chính (nhánh HAF), 1 trong 136 câu trả lời và 1 trong 24 hướng
  cuối đổi; ở bản Instruct, 1 trong 126 câu trả lời đổi và không hướng nào trong 52 hướng (13 mẫu, bốn nhánh) đổi.
- Không có kết luận nào về độ chính xác.

### Hai câu trả lời khác nhau

- **Bản chính, tháng 11/2024, mẫu GAS:** bản phân tích đầu tiên của mẫu khác ở nhận định và câu tóm tắt. Các lượt gọi
  sau của mẫu vì thế nhận yêu cầu khác, và quyết định cuối của HAF đổi từ UP sang ABSTAIN.
- **Bản Instruct, tháng 7/2024, mẫu ACB, nhánh L1:** quyết định khác ở câu chữ của nhận định và câu tóm tắt. Hướng (UP),
  độ tin cậy (0,85) và các dòng bằng chứng được dẫn giống nhau.
- **Cả hai đều là yêu cầu đầu tiên của run** (xem sau khi có kết quả). Ở run đã có, yêu cầu này đến sau các yêu cầu
  khác; ở run chạy lại, nó bắt đầu từ bộ nhớ đệm rỗng. Trong sáu cặp khác lịch sử, yêu cầu đầu tiên có câu trả lời khác
  ở 2 cặp và giống ở 4 cặp. Cả 256 yêu cầu chung còn lại đều có cùng câu trả lời.
- Điều này khớp với giả thuyết về bộ nhớ đệm: sau yêu cầu đầu tiên, hai lần chạy có cùng các lời nhắc đứng trước. Đây
  là quan sát trên hai trường hợp, chưa phải bằng chứng về nguyên nhân.

### So với khác biệt giữa hai bản Ollama

Phần này xem sau khi có kết quả và nằm ngoài bốn phép so sánh đã đăng ký. Hai run khác bản Ollama không được mã đã đăng
ký nhận, nên các số ở hàng đầu được đếm bằng cùng thước đo nhưng không niêm phong.

| Hai lần chạy của bản chính, nhánh HAF, validation | Yêu cầu chung có cùng câu trả lời | Mẫu có cùng hướng cuối |
|---|---:|---:|
| Run đã khóa trên 0.40.21 so với lượt 0 trên 0.40.24 (phép so phụ của tài liệu 75) | 28/91 | 21/29 |
| Cùng 0.40.24, khác lịch sử | 135/136 | 23/24 |
| Cùng 0.40.24, cùng lịch sử | 87/87 | 15/15 |

- **8 mẫu đổi hướng ở tài liệu 75 không phải là mức dao động của một lần chạy lại.** Trong cùng bản 0.40.24, chạy lại
  chỉ đổi 1 trong 24 hướng. [Tài liệu 63](63-final-pipeline.md) cũng ghi rằng trên 0.40.21 cùng một yêu cầu gửi hai lần
  cho kết quả giống hệt.
- **Khác biệt đó đi cùng việc đổi môi trường chạy từ 0.40.21 sang 0.40.24.** Đây là suy luận loại trừ, không phải
  phép đo có kiểm soát: hai run còn khác nhau về thời điểm và lịch sử máy chủ, và phép đo này không cho biết yếu tố nào
  trong việc đổi bản gây ra khác biệt. Chẩn đoán runtime đăng ký ở tài liệu 66 vẫn chưa chạy.

### Hệ quả với các tài liệu trước (quy tắc 8)

- **Tài liệu 75:** câu "số mẫu đổi hướng do dòng tỷ đồng không lớn hơn số mẫu đổi hướng khi chỉ chạy lại" dùng sai
  thước so. Hai phía của tài liệu 75 đều chạy trên 0.40.24, nơi chạy lại đổi 1 trong 24 hướng HAF ở bản chính và
  không hướng nào trong 13 hướng HAF ở bản Instruct. Số mẫu đổi hướng ở đó (7 và 6 trên 29) vì thế lớn hơn mức dao
  động chạy lại. Kết luận theo quy tắc của tài liệu 75 không đổi.
- **Tài liệu 77:** số hướng khác nhau giữa hai phía (16 đến 34 trên 76 mẫu tùy nhánh) và mức giảm tỉ lệ trả lời lớn hơn
  nhiều so với mức dao động đo được ở bản Instruct.
- **Tài liệu 70 và 73:** hai phía của mỗi so sánh đều chạy trên 0.40.24, nên mức dao động chạy lại nhỏ so với các khác
  biệt đã báo. Nguồn bất định chính vẫn là số tháng ít.
- **Tài liệu 66:** so sánh bản chính với bản Instruct vẫn gộp model với môi trường chạy. Mức dao động chạy lại trong
  cùng một bản Ollama là nhỏ ở cả hai model; khác biệt giữa hai bản Ollama ở model chính thì không nhỏ.
- Không kết quả đã khóa nào đổi.

### Dùng thế nào

- **Một run đã lưu đại diện được cho cấu hình của nó trên cùng bản Ollama:** chạy lại cho gần như đúng các câu trả lời
  cũ. Các so sánh giữa hai phía cùng bản Ollama không cần đọc dè dặt hơn vì lý do chạy lại.
- **So sánh giữa hai bản Ollama phải ghi rõ là khác môi trường chạy,** vì khác biệt ở đó lớn hơn nhiều so với mức dao
  động chạy lại.
- **Gỡ model trước mỗi run** là cách rẻ để một run lặp lại được từng câu trả lời. Các run mới nên làm vậy.

### Giới hạn của kết quả

- **Cỡ mẫu nhỏ:** cặp cùng lịch sử có 5 mẫu ở bản chính và 13 mẫu ở bản Instruct; cặp khác lịch sử có 24 và 13 mẫu.
  "1 trong 24" hay "0 trong 52" là số đếm thô, không phải một tỉ lệ ước lượng chắc.
- **"Khác lịch sử" ở đây chỉ là khác về những gì máy chủ đã trả lời trước run.** Thứ tự mẫu trong run giống nhau ở hai
  lần chạy. Đổi thứ tự mẫu hay gửi nhiều yêu cầu cùng lúc chưa được đo.
- Bản chính chỉ đo nhánh HAF trên 29 mẫu của 5 công ty; bản Instruct chỉ đo hai tháng.
- Một máy, một GPU, một bản Ollama. Kết quả không nói gì về bản khác hay máy khác.
- **Một bước bị gián đoạn:** lượt 1 của tháng 12/2024 bị cắt khi máy tắt khoảng 09:24 UTC ngày 25/12/2026. Run dở
  `20261225T091800Z-7bab5ffb` (15 lượt gọi) được giữ nguyên, không niêm phong; bước này chạy lại từ đầu ngày 26/12/2026
  (quy tắc 7).

### Các run

- Bản chính, lượt 0 (run của tài liệu 75), tháng 7 đến 12/2024: `20261224T112730Z-14e4de3f`,
  `20261224T115357Z-e99f327e`, `20261224T121723Z-4f65632e`, `20261224T124532Z-32a13a68`, `20261224T135758Z-a1116b27`,
  `20261224T141615Z-631f21eb`.
- Bản chính, lượt 1, tháng 7 đến 12/2024: `20261225T081344Z-69275284`, `20261225T082724Z-0cd487f8`,
  `20261225T083957Z-5375a243`, `20261225T085501Z-336301e3`, `20261225T090807Z-f0f55067`, `20261226T073648Z-38ad1e2d`.
- Bản chính, lượt 2, tháng 7/2024: `20261226T075058Z-a73252ac`.
- Bản Instruct, tháng 5/2024: run đã có `20261220T035332Z-789624f5`, chạy lại `20261226T080349Z-74700d88`.
- Bản Instruct, tháng 7/2024: run đã có `20261220T044731Z-72a44373`, chạy lại `20261226T085249Z-da1b3764`.
- So sánh đã niêm phong: bản chính cùng lịch sử `20261226T093952Z-35859b34`, bản chính khác lịch sử
  `20261226T094035Z-9658d016`, bản Instruct cùng lịch sử `20261226T094113Z-be8a9a7a`, bản Instruct khác lịch sử
  `20261226T094148Z-2caab3b2`.

## Lệnh

```powershell
.\run.ps1 final-statement-units --build <run validation đã khóa của bản chính> --side base
.\run.ps1 final-pipeline-instruct --split development --months 2024-05
.\run.ps1 final-pipeline-instruct --split validation --months 2024-07
.\run.ps1 final-rerun-noise --pairs <run đã có>:<run chạy lại>,<...>:<...>
```
