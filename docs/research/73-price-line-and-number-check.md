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

## Kết quả của bước kiểm số

Tính ngày 24/12/2026, không gọi model.

**Trên hai bảng đã có nhãn** (run `20261224T030210Z-272322ac`):

| | Tìm được | Gắn cờ nhầm | Youden |
|---|---:|---:|---:|
| Tài liệu 71, cách cũ | 9/28 | 5/70 | 0,25 |
| Tài liệu 71, cách sửa | 8/28 | 3/70 | 0,24 |
| Tài liệu 72, cách cũ | 7/54 | 17/103 | −0,04 |
| Tài liệu 72, cách sửa | 7/54 | 2/103 | 0,11 |

Bản sửa bỏ gần hết cờ nhầm nhưng không tìm được thêm nhận định sai nào: phần lớn lỗi về nghĩa không
nằm ở con số.

**Trên các run test 2025** (`20261224T030306Z-878247c9`, `20261224T030432Z-4080f4e4`,
`20261224T030242Z-90f279f7`), tỉ lệ nhận định có số không nằm trong dòng được trích:

| Nhánh | Số nhận định | Cách cũ | Cách sửa |
|---|---:|---:|---:|
| Bản chính, HAF | 445 | 19,6% | 9,7% |
| Bản chính, A5 | 444 | 19,1% | 10,4% |
| Bản chính, L2 | 446 | 19,3% | 8,3% |
| Bản chính, L1 | 439 | 14,4% | 3,6% |
| Bản chính, D2 | 447 | 17,4% | 4,7% |
| Bản chính, A7 | 445 | 9,7% | 3,8% |
| Bản Instruct, HAF | 447 | 11,2% | 10,7% |
| Bản Instruct, L2 | 447 | 11,2% | 9,4% |
| Bản Instruct, L1 | 447 | 9,2% | 6,3% |
| Bản Instruct, D2 | 447 | 7,8% | 7,8% |
| v2.1, L2 | 298 | 4,4% | 2,7% |

- **Tỉ lệ cũ thổi phồng lỗi**, nhiều nhất ở bản chính, vì model này hay viết kèm năm.
- **Phần lớn lỗi còn lại là dẫn sai dòng, không phải bịa số.** Trong 341 nhận định còn bị gắn cờ, 329 có
  con số nằm ở một dòng bằng chứng khác mà model đã đọc (bản chính 175/180, Instruct 148/153,
  v2.1 6/8). Phép so này chỉ dò chuỗi chữ số, nên vài mục có thể trùng ngẫu nhiên.
  - **Đính chính cùng ngày (tài liệu 74):** câu này đúng với bản chính. Ở bản Instruct, 110 trong 153 nhận định
    bị gắn cờ thật ra dẫn đúng dòng nhưng viết ID sai dạng (`/R2` thay vì `R2`); đọc lại ID thì còn 43.
- **Nên báo cả hai số.** Cách cũ là thước đo đã khóa; cách sửa ghi bên cạnh và nói rõ là hậu kiểm.

## Kết quả của dòng giá

Chạy ngày 24/12/2026 trên sáu tháng validation, 76 mẫu. Mọi lượt gọi đúng lược đồ, replay khớp, không
tháng nào phải chạy lại. 135 lượt gọi giống hệt bản cũ được dùng lại.

**Kết luận theo quy tắc: sửa có tác dụng.** Tỉ lệ nhận định không có căn cứ của chuyên gia kỹ thuật giảm
từ 40,7% xuống 11,0%, hiệu số −0,30, khoảng [−0,41; −0,19] theo khối tháng và [−0,39; −0,21] theo khối mẫu.

| Nhận định không có căn cứ | Bản cũ | Bản sửa |
|---|---:|---:|
| Chuyên gia kỹ thuật (thước đo chính) | 77/189 (40,7%) | 25/228 (11,0%) |
| Trong đó so biến động với VNINDEX | 26/31 | 3/66 |
| Nhận định cuối cùng của HAF có dẫn dòng giá | 17/31 (54,8%) | 8/43 (18,6%) |

- Mục "chỉ là ý kiến" không tính vào mẫu số: bản cũ có 13 mục, bản sửa không có.
- **Nhãn:** 504 mục, hai lượt chấm khớp 495 (98,2%); agent thứ ba chấm 9 mục còn lại. Nhật ký cho thấy
  mỗi agent chỉ mở thư mục của mình và đọc đủ các mục. Đây là nhãn AI, và các lượt chấm đều là Claude
  nên có thể sai giống nhau.
- Script đếm lại độc lập từ tệp gốc cho cùng các số trên.
- Hai trong 76 lượt gọi quyết định vượt 4.096 token ở mỗi bên.

**Phân tích thêm sau khi thấy kết quả** (không đăng ký trước):

- **Phần lớn mức giảm đến từ việc nay đã có số để so.** Nhận định thiếu bằng chứng giảm từ 49 xuống 4.
  Nhận định trái với bằng chứng giảm ít hơn, từ 28/189 (14,8%) xuống 21/228 (9,2%), hiệu số −0,06,
  khoảng [−0,08; −0,03].
- Bỏ các nhận định so biến động với VNINDEX, tỉ lệ không có căn cứ vẫn giảm từ 32,3% xuống 13,6%.
- **Lỗi còn lại chủ yếu là so sai thứ tự hai số**, ví dụ viết −1,83% thấp hơn −1,98%.
- Ở bản sửa, cả 228 nhận định đều nhắc VNINDEX (bản cũ 136/189).

**Dự báo không tốt lên, và trên validation còn kém hơn** (chỉ để mô tả):

| HAF, 76 mẫu | Bản cũ | Bản sửa |
|---|---:|---:|
| Có trả lời | 66 | 70 |
| UP / DOWN / ABSTAIN | 56 / 10 / 10 | 55 / 15 / 6 |
| Macro-F1 | 0,345 | 0,286 |
| Balanced accuracy | 0,555 | 0,424 |
| Trích dẫn hợp lệ | 89,9% | 86,0% |

- 23 trong 76 mẫu đổi dự đoán.
- Trên 62 mẫu cả hai bên cùng trả lời (hậu kiểm): balanced accuracy −0,13, khoảng [−0,29; −0,06];
  Macro-F1 −0,04, khoảng [−0,10; 0,02]. Chỉ 11 mẫu đổi hướng và chỉ 14 mẫu có nhãn UP, nên con số này
  dễ dao động, nhưng không thể coi là bằng chứng rằng bản sửa vô hại với dự báo.
- **Đính chính về trích dẫn (tài liệu 74):** 89,9% và 86,0% chỉ phản ánh ID viết sai dạng; đọc lại ID thì cả hai
  bên là 100%. Vì vậy bảng nhận định cuối cùng ở trên cũng bỏ sót các nhận định viết `/T`: 3 ở bản cũ và
  4 ở bản sửa. Thước đo chính không bị ảnh hưởng, vì nó lấy mọi nhận định của chuyên gia kỹ thuật.
- **Đọc chung:** nhận định về giá đúng hơn không kéo theo dự báo tốt hơn.

Các run: bản sửa `20261224T030221Z-4491d189`, `20261224T032646Z-fe07b4f5`, `20261224T034921Z-71ad8bb0`, `20261224T040925Z-f10bda9b`, `20261224T043044Z-63dcd3fa`, `20261224T045029Z-b4e2e1f1`;
bảng `20261224T051357Z-24e671b3`, nhãn `20261224T051738Z-0feb97e5`, đánh giá `20261224T051807Z-35caa432`.

**Dùng thế nào:** kết quả đã khóa giữ nguyên và bản sửa không chạy trên test. Khóa luận có thể nêu nó như
một lỗi thiết kế bằng chứng đã tìm ra, sửa và đo được trên validation.

## Giới hạn biết trước

- Bản sửa đưa thêm độ lệch chuẩn của VNINDEX, nên một phép so sánh trước đây không kiểm được nay thành
  kiểm được. Đó là mục đích của bản sửa, nhưng cũng có nghĩa một phần mức giảm là đương nhiên.
- Lỗi được tìm thấy trên bản chính (Qwen3-4B-Thinking), còn phép đo chạy trên bản Instruct vì chỉ bản
  này có run nền trên bản Ollama cố định.
- Người chấm thấy dòng bằng chứng nên thấy được hai dạng dòng giá khác nhau, dù không được cho biết có
  hai phiên bản.
- Chỉ có sáu tháng, nên khoảng tin cậy theo khối tháng thô.
- Ngữ cảnh của model là 4.096 token. Ở bản cũ, 2 trong 76 lượt gọi quyết định đã vượt mức này. Dòng mới dài
  hơn một chút; số lượt vượt ở hai bên được báo cùng kết quả.
- Sửa nhận định về giá không có nghĩa là dự báo giá tốt hơn.
- **Ghi chú 26/12/2026 ([tài liệu 78](78-rerun-noise.md)):** hai phía của so sánh dòng giá đều chạy trên Ollama
  0.40.24. Trên bản này, chạy lại một tháng validation của bản Instruct cho cùng hướng ở cả 52 quyết định cuối (13 mẫu,
  bốn nhánh) và cùng câu trả lời ở 125/126 yêu cầu. Chạy lại vì thế không phải là nguồn dao động đáng kể của so sánh
  này. Phép đo chỉ có một tháng.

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
