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

## Kết quả

Chạy ngày 24/12/2026, sau khi quy tắc đã commit (`4b21e24`).

| Bước | Run |
|---|---|
| Bảng (157 nhận định, 81 mẫu) | `20261224T013604Z-b1a3b800` |
| Nhãn đã niêm phong | `20261224T014034Z-c8cc54db` |
| Model đọc bảng một lần, 157 lượt gọi, không lượt nào hỏng | `20261224T014046Z-cd988435` |
| Đánh giá | `20261224T020757Z-f49a13fc` |

**Nhãn:** 103 có căn cứ, 26 bị nói ngược, 28 thiếu căn cứ; tức 54 trong 157 (34,4%) không có căn cứ.
Hai lượt chấm giống nhau ở 151 mục (96%); sáu mục còn lại lấy nhãn của agent thứ ba.

| | Lần đầu (tài liệu 71) | Kiểm lại: model | Kiểm lại: bước kiểm số |
|---|---:|---:|---:|
| Tìm được nhận định không có căn cứ | 20/28 (71%) | 24/54 (44%) | 7/54 (13%) |
| Gắn cờ nhầm nhận định có căn cứ | 12/70 (17%) | 20/103 (19%) | 17/103 (17%) |
| Youden | 0,54 [0,40; 0,71] | 0,25 [0,14; 0,38] | −0,04 |
| Không có căn cứ còn lại nếu bỏ mục bị gắn cờ | 28,6% → 12,1% | 34,4% → 26,5% | 34,4% → 35,3% |

- **Model trừ bước kiểm số:** +0,29, khoảng [0,18; 0,41].
- **Kết luận theo quy tắc 8: lặp lại được.** Chỉ xét 151 mục hai agent chấm giống nhau thì kết luận
  không đổi (Youden 0,27; hiệu +0,30 [0,19; 0,42]).
- **Nhưng tác dụng yếu hơn lần đầu nhiều.** Youden giảm hơn một nửa, và hai khoảng tin cậy không giao
  nhau. Hiệu +0,29 giữ nguyên chỉ vì bước kiểm số cũng kém đi trên bảng mới.

## Phân tích thêm (xem sau khi có kết quả, chỉ để mô tả)

**Bước kiểm số gắn cờ nhầm vì năm.** 16 trong 17 lần gắn cờ nhầm chỉ do nhận định nhắc năm (2023, 2024,
2025) mà đoạn trích không ghi. Nếu bỏ qua các số là năm:

| | Bảng RQ3 | Bảng mới |
|---|---:|---:|
| Kiểm số, bỏ qua năm: tìm được | 7/28 | 4/54 |
| Kiểm số, bỏ qua năm: gắn cờ nhầm | 1/70 | 1/103 |
| Model trừ kiểm số bỏ qua năm (Youden) | +0,31 [0,10; 0,51] | +0,19 [0,08; 0,31] |

So với bước kiểm số đã bớt lỗi này, model vẫn hơn, nhưng mức hơn là khoảng 0,19 chứ không phải 0,29.

**Model hỏng ở nhận định về giá.** Trên 24 nhận định dẫn dòng tóm tắt giá, model tìm được 1 trong 10 và
gắn cờ nhầm 6 trong 14. Trên 133 nhận định chỉ dẫn văn bản, model tìm được 23 trong 44 và gắn cờ
nhầm 14 trong 89 (Youden 0,37; lần đầu là 0,52 trên phần tương ứng). Vậy nhận định về giá giải
thích một phần mức giảm, không phải tất cả.

**Lỗi của chính các nhánh HAF và A5, lộ ra khi chấm:**

- 12 nhận định so độ lệch chuẩn của mã với VNINDEX, 8 trong số đó không có căn cứ. Dòng tóm tắt giá
  ghi "độ lệch chuẩn lợi suất ngày 20 phiên 1.58%; VNINDEX 20 phiên 8.67%", và model đọc 8,67% (lợi
  suất VNINDEX) thành độ lệch chuẩn. Câu chữ của dòng này dễ gây hiểu nhầm. Tài liệu 73 sửa dòng này
  và bước kiểm số, rồi đo lại trên validation.
- Bốn nhận định gán kết quả của công ty con TCBS cho TCB (lãi lũy kế tăng 58,6%, vượt kế hoạch
  130%). Model bắt được một.
- Hai nhận định gán lời của ông Nguyễn Duy Hưng cho kinh tế trưởng SSI.

## Cách đọc

- **Có tín hiệu thật, nhưng chưa đủ để dùng làm bộ lọc.** Bỏ mọi mục bị gắn cờ sẽ mất 20 nhận định
  đúng để loại 24 nhận định sai, và 26,5% phần còn lại vẫn không có căn cứ. Theo nhánh: HAF 50/146
  xuống 28/108, A5 48/144 xuống 25/102.
- **Khi trích kết quả P3, dùng số của bảng mới** (44% tìm được, Youden 0,25). Số của tài liệu 71 lấy từ
  chính bảng đã gợi ra ý tưởng, nên phải đi kèm số này.
- **Không đổi RQ3 và không liên quan tới dự báo giá.** Thí nghiệm không chạy lại nhánh nào.
- **Chưa biết hết vì sao yếu đi.** Có thể do lần đầu gặp may, do bảng mới nghiêng về mã khác, hoặc do
  người chấm khác (lần này là Opus 5.6, lần trước là Opus 5.5) và có thể chấm chặt hơn.

## Sai lệch và giới hạn của lần chạy này

- **Ba agent thấy nhầm đầu vào của phần khác.** Các agent dùng chung một thư mục tạm nên script hiển
  thị bị ghi đè: ba agent thấy 16 câu cùng bằng chứng của phần 1, không có nhãn. Nhật ký cho thấy
  không agent nào thấy nhãn của agent khác, và hai agent chấm phần 1 không thấy dòng nào của phần
  khác.
- **Vẫn còn câu gần trùng.** Quy tắc 2 chỉ bỏ câu trùng nguyên văn. Năm cặp chỉ khác nhau ở thẻ trích
  dẫn như "[R1]" hoặc dấu chấm cuối câu, và vài nhận định cùng nói về một sự kiện (kế hoạch của DPM, quý 1 của MWG).
- **Độ khớp 96% là giữa các agent cùng một model**, nên cao hơn mức hai người chấm độc lập thường đạt.

## Lệnh

```powershell
.\run.ps1 final-claim-replication --sheet
.\run.ps1 final-claim-replication --labels <run bảng> --first a.csv --second b.csv --third c.csv
.\run.ps1 final-claim-replication --read <run nhãn>
.\run.ps1 final-claim-replication --evaluate <run đọc>
```
