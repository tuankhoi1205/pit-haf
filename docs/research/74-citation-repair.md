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

## Kết quả của bước dọn ID và sửa dòng trích

Chạy ngày 24/12/2026 trên 36 run test, không gọi model.

**Dọn ID.** Bản Instruct viết sai dạng ID ở 160 trong 1.788 nhận định; bản chính và v2.1 không mắc. Đọc lại được
cả 160, nên trích dẫn hợp lệ của bản Instruct là 100% ở cả bốn nhánh. Trong 117 nhận định kiểm được bằng con
số, 110 (94%) có đủ số nằm trong dòng lấy ra; ở các dòng còn lại tỉ lệ này là 11%.

**Nhận định có số không nằm trong dòng được trích:**

| Nhánh | Số nhận định | Trước (cách đếm tài liệu 73) | Sau khi dọn ID | Sau khi sửa dòng trích |
|---|---:|---:|---:|---:|
| Bản chính, HAF | 445 | 43 (9,7%) | 43 (9,7%) | 6 (1,3%) |
| Bản chính, L2 | 446 | 37 (8,3%) | 37 (8,3%) | 19 (4,3%) |
| Bản Instruct, HAF | 447 | 48 (10,7%) | 21 (4,7%) | 9 (2,0%) |
| Bản Instruct, L2 | 447 | 42 (9,4%) | 20 (4,5%) | 5 (1,1%) |
| Bản Instruct, L1 | 447 | 28 (6,3%) | 1 (0,2%) | 1 (0,2%) |
| Bản Instruct, D2 | 447 | 35 (7,8%) | 1 (0,2%) | 0 |
| v2.1, L2 | 298 | 8 (2,7%) | 8 (2,7%) | 4 (1,3%) |

**Hết cờ không có nghĩa là đúng.** Trong 86 nhận định được sửa của HAF và L2, tỉ lệ không có căn cứ giảm từ
93,0% (80) xuống 51,2% (44), hiệu số −0,42, khoảng [−0,51; −0,33] theo khối tháng.

**Kết luận theo quy tắc: có lợi nhưng trích dẫn còn yếu.** 36 nhận định trở thành có căn cứ, nhưng 44 nhận định
trái với chính dòng vừa được thêm.

- **Nhãn:** 172 mục, hai lượt chấm khớp 171; agent thứ ba chấm mục còn lại, trộn với năm mục khác. Nhật ký cho
  thấy mỗi agent chỉ mở thư mục của mình. Script đếm lại từ tệp gốc cho cùng số.
- Trước khi sửa, 80 trong 86 nhận định đã không có căn cứ. Vậy sau khi dọn ID, cờ số liệu là dấu hiệu xấu đáng tin
  ở nhóm này: **nên giữ cờ kể cả khi đã tìm ra dòng đúng**.
- Nhận định lặp lại qua các tháng: 86 nhận định chỉ có 64 câu khác nhau. Tính theo khối công ty (11 mã), khoảng là
  [−0,69; −0,19].

**Vì sao còn sai** (đọc sau khi có kết quả):

- 24 trong 44 viết số kiểu Anh: "11,793 tỷ" trong khi bằng chứng là 11.793 tỷ, tức là nhỏ đi 1.000 lần.
- Còn lại: gán nhầm năm của kế hoạch, viết "vượt kế hoạch" khi thực tế thấp hơn, và lấy số của công ty con TCBS
  cho Techcombank.

**Nhãn AI không nhất quán ở kiểu viết số này.** Ở tài liệu 71 và 72, năm mục cùng kiểu viết được chấm là có căn cứ, có
ghi chú "cùng chữ số"; lần này gần như mọi mục như vậy bị chấm là sai. Nếu đọc như trước, 23 nhận định chỉ sai mỗi
dạng số sẽ thành có căn cứ, tỉ lệ sau khi sửa còn 21/86 (24,4%) và kết luận sẽ là "nên dùng". Kết luận chính thức vẫn
theo nhãn đã niêm phong.

- **Bài học:** hai lượt chấm khớp 99% chỉ cho biết các agent đọc giống nhau, không chứng tỏ nhãn đúng.
- **RQ3 không đổi kết luận.** Bốn mục như vậy trong bảng RQ3 đều thuộc cả HAF lẫn A5. Đọc chặt thì tỉ lệ của cả hai
  tăng từ 27,8% lên 32,2%, hiệu số vẫn là 0.

## Bước thứ ba: dạng số

Nghĩ ra sau khi có kết quả ở trên. Quy tắc dưới đây được commit trước khi lập bảng chấm mới.

**Đã biết trước:** ở bản chính, khoảng 37 nhận định của HAF, 37 của A5 và 14 của L2 viết kiểu này; ở bản Instruct
khoảng 4 mỗi nhánh. Ba nhánh không có công cụ BCTC (L1, D2, A7) không mắc lần nào. Công cụ đưa số đầy đủ
(11.793.095.479.543 VND) và model tự rút gọn, nên đó nhiều khả năng là nơi sinh lỗi.

- **Cách sửa:** đổi "11,793" thành "11.793" chỉ khi một dòng được trích (sau khi dọn và sửa) viết số đó bằng dấu chấm và
  không dòng nào viết bằng dấu phẩy. Không đổi gì khác.
- **Đo:** mọi nhận định bị đổi của HAF và L2 trong cùng 36 run, chấm mù bản trước và bản sau với cùng bằng chứng, cùng
  cách chấm và cùng quy tắc kết luận với bước sửa dòng trích (ngưỡng 34,4%).
- **Rủi ro biết trước:** nếu người chấm coi "11,793 tỷ" là đúng như ở tài liệu 71, bước này sẽ ra "chưa thấy lợi" dù câu chữ
  có đúng hơn. Hướng dẫn chấm giữ nguyên, không thêm gợi ý về dạng số.

## Kết quả của bước dạng số

**Kết luận theo quy tắc: nên dùng, nhưng phải thêm một điều kiện về đơn vị.** Trong 59 nhận định bị đổi, tỉ lệ không có
căn cứ giảm từ 94,9% (56) xuống 28,8% (17), hiệu số −0,66, khoảng [−0,82; −0,52] theo khối tháng.

| Nhận định bị đổi | Số nhận định | Không có căn cứ trước | Sau |
|---|---:|---:|---:|
| Bản chính, HAF | 37 | 37 | 7 |
| Bản chính, L2 | 14 | 14 | 3 |
| Bản Instruct, HAF | 4 | 2 | 4 |
| Bản Instruct, L2 | 4 | 3 | 3 |

- **Bước này làm sai bốn nhận định của bản Instruct.** Chúng viết "33,853 nghìn tỷ", vốn đã đúng vì đơn vị là nghìn tỷ, và
  bị đổi thành "33.853 nghìn tỷ", lớn lên 1.000 lần.
- **Đã sửa sau khi thấy kết quả:** không đổi số đứng trước "nghìn" hoặc "ngàn". Tính lại trên cùng bộ nhãn, còn 55 nhận định
  bị đổi, tỉ lệ không có căn cứ từ 55/55 xuống 13/55 (23,6%). Bảng đã niêm phong dùng bản mã ở commit `18abe2b`.
- **Bằng chứng hẹp:** 59 nhận định chỉ có 34 câu khác nhau ở 5 công ty, riêng GAS và Techcombank chiếm 50. Tính theo khối
  công ty, khoảng là [−0,87; 0,20], chưa kết luận.
- **Nhãn:** 118 mục, hai lượt chấm khớp 116, agent thứ ba chấm hai mục còn lại. Script đếm lại từ tệp gốc cho cùng số.
- Tỉ lệ "trước" phụ thuộc cách đọc "11,793 tỷ" đã nêu ở trên. Tỉ lệ "sau" thì không: khi đã viết đúng dạng, hai cách đọc
  cho cùng kết quả.

## Dùng thế nào

- **Dọn ID và sửa dạng số** nên có trong mọi lần đánh giá về sau, vì cả hai chỉ sửa cách viết.
- **Sửa dòng trích** chỉ nên dùng để chỉ cho người đọc dòng chứa con số. Cờ số liệu phải giữ, vì một nửa số nhận định được
  sửa vẫn sai.
- Ở HAF của bản chính, hai bước cộng lại làm khoảng 40 trong 445 nhận định (9%) hết thiếu căn cứ; ở L2 khoảng 18 trong 446 (4%).
- **Gốc của lỗi dạng số là đầu vào.** Nếu chạy lại pipeline, nên đưa số BCTC theo tỷ đồng thay vì từng đồng, để model không
  phải tự đổi đơn vị. Việc này chưa thử.
- Kết quả đã khóa giữ nguyên, và không bước nào ở đây đổi dự báo.

Các run: bảng sửa dòng trích `20261224T072417Z-f26191ad`, nhãn `20261224T072658Z-7ccffaa8`, đánh giá `20261224T072701Z-c290c88a`;
bảng dạng số `20261224T073047Z-6a2f3fbf`, nhãn `20261224T073234Z-4f445b72`, đánh giá `20261224T073237Z-28bdd946`.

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
.\run.ps1 final-number-format --sheet <các run, cách nhau dấu phẩy>
```
