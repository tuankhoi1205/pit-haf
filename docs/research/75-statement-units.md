# 75. Đưa số báo cáo tài chính theo tỷ đồng (thăm dò, chỉ trên validation)

## Vì sao làm

Tài liệu 74 thấy HAF bản chính viết "11,793 tỷ" khi bằng chứng là 11.793 tỷ, tức là nhỏ đi 1.000 lần. Công cụ
báo cáo tài chính (BCTC) đưa số đầy đủ (11.793.095.479.543 VND) và model tự rút gọn, nên nơi sinh lỗi nhiều khả
năng là đầu vào. Ở đây dòng BCTC được viết sẵn theo tỷ đồng để model không phải đổi đơn vị.

## Thay đổi

| | Dòng cũ | Dòng mới |
|---|---|---|
| Số theo VND | `profit_after_tax năm 2023: 11.793.095.479.543 VND (mã 60, …)` | `profit_after_tax năm 2023: 11.793 tỷ đồng (mã 60, …)` |
| Số theo triệu đồng | `… 18.190.866 triệu đồng (…)` | `… 18.191 tỷ đồng (…)` |
| Số âm | `… (14.126.565.762.736) VND (…)` | `… -14.127 tỷ đồng (…)` |

Số được làm tròn tới tỷ đồng, hoặc tới 0,1 tỷ khi nhỏ hơn 100 tỷ. Tên dòng, năm, mã số, nhãn, lời nhắc, model và
mọi phần khác giữ nguyên. Chỉ có một cách viết, không thử nhiều cách rồi chọn.

## Quy tắc đặt trước

Viết và commit trước khi chạy model.

**Đã biết trước**, từ các run đã niêm phong:

- **Lỗi "11,793 tỷ" không có lần nào trên validation:** 0 trong 87 nhận định của HAF bản chính trên các mẫu có dòng
  BCTC, và bản Instruct cũng vậy. Bản chính viết "11,793 nghìn tỷ", vốn đúng. Lỗi nằm ở tập test (22 trong 199) và ở
  development với lời nhắc v1.2 (5 trong 111). Vậy phép đo này **không thể** cho thấy lỗi đó giảm. Câu hỏi đo được ở
  đây là: nhận định dẫn dòng BCTC có đúng hơn nói chung không, và cách viết mới có sinh ra lỗi khác không.
- Tôi đã đọc các nhận định dẫn dòng BCTC của phía cũ. Trong đó có lỗi không liên quan tới đơn vị, ví dụ "doanh thu
  141.409 tỷ đồng, vượt kế hoạch 150.000 tỷ đồng". Dòng mới không nhắm vào loại lỗi này.

1. **Dữ liệu:** validation, tháng 7 đến 12/2024, chỉ 29 trong 76 mẫu có dòng BCTC (FPT, GAS, HPG, TCB, VNM). Ở các mẫu
   còn lại hai phía giống hệt nhau nên không chạy. Mã từ chối tập test.
2. **Hai model, chỉ nhánh HAF, cùng Ollama 0.40.24:**
   - Bản chính: run validation đã khóa dùng Ollama 0.40.21, nên phía cũ được chạy lại trên 0.40.24.
   - Bản Instruct: run validation đã có sẵn trên 0.40.24 và được dùng làm phía cũ.
   - Lượt gọi mà dòng BCTC không chạm tới thì dùng lại câu trả lời của phía cũ.
3. **Nhận định được chấm:** mọi nhận định của chuyên gia cơ bản và của quyết định cuối có trích ít nhất một dòng BCTC
   (sau khi dọn ID như tài liệu 74). Câu chữ không sửa gì.
4. **Nhãn AI**, cùng rubric với tài liệu 72 đến 74: hai lượt chấm độc lập, agent thứ ba chấm mục hai lượt khác nhau.
   Agent không được cho biết có hai phía.
5. **Thước đo chính:** tỉ lệ không có căn cứ của phía mới trừ phía cũ, gộp hai model và hai loại nhận định. Khoảng tin cậy
   95% bằng bootstrap 2.000 lần theo khối tháng, seed 20261127.
   - **nên dùng:** cả khoảng dưới 0, và số nhận định có căn cứ của phía mới không ít hơn phía cũ;
   - **đúng hơn nhưng ít dùng dòng BCTC hơn:** cả khoảng dưới 0 nhưng số nhận định có căn cứ giảm;
   - **có hại:** cả khoảng trên 0;
   - **chưa kết luận:** còn lại.
6. **Báo thêm, chỉ để mô tả:** từng model, từng loại nhận định, khối công ty, số lần viết kiểu "11,793 tỷ", và hướng dự
   đoán của hai phía. Hướng dự đoán không phải lý do để dùng hay bỏ thay đổi này.
7. **Phép so phụ:** phía cũ của bản chính chạy lại trên 0.40.24 được so với run đã khóa trên 0.40.21. Lời nhắc giống hệt,
   nên khác biệt là do phiên bản Ollama. Số này cho biết phiên bản ảnh hưởng tới mức nào khi so bản chính với bản
   Instruct (tài liệu 66).

## Kết quả

**Kết luận theo quy tắc: chưa kết luận.** Không có dấu hiệu dòng tỷ đồng làm nhận định đúng hơn, nên thay đổi này không
được đưa vào HAF.

| Gộp hai model, hai loại nhận định | Phía cũ | Phía mới |
|---|---:|---:|
| Nhận định có nội dung kiểm được | 109 | 103 |
| Không có căn cứ | 57 (52,3%) | 57 (55,3%) |
| Trong đó trái với bằng chứng | 1 | 5 |
| Có căn cứ | 52 | 46 |
| Viết kiểu "11,793 tỷ" | 0 | 0 |

Phía mới trừ phía cũ: **+3,0 điểm phần trăm, khoảng tin cậy 95% từ −10,8 đến +14,6** (bootstrap theo 6 khối tháng).
Bootstrap theo 5 khối công ty cho khoảng từ −25,8 đến +18,7.

| Không có căn cứ / nhận định kiểm được | Phía cũ | Phía mới |
|---|---:|---:|
| Bản chính, chuyên gia cơ bản | 13/16 | 17/19 |
| Bản chính, quyết định cuối | 14/17 | 12/14 |
| Bản Instruct, chuyên gia cơ bản | 22/50 | 18/43 |
| Bản Instruct, quyết định cuối | 8/26 | 10/27 |
| FPT | 0/5 | 0/5 |
| GAS | 23/37 | 30/36 |
| HPG | 7/18 | 1/12 |
| TCB | 12/32 | 15/28 |
| VNM | 15/17 | 11/22 |

Từng model: bản chính +6,1 điểm (từ −27,5 đến +29,4), bản Instruct +0,5 điểm (từ −13,7 đến +11,5).

Đọc kết quả, phần dưới đây chỉ để mô tả:

- **Lỗi không nằm ở đơn vị.** Phần lớn nhận định không có căn cứ chép đúng con số của dòng BCTC rồi thêm một phép so mà
  dòng đó không có, như "vượt kế hoạch đề ra" hay "tăng 28% so với năm 2022". Theo ghi chú của lượt chấm thứ nhất, xếp
  loại bằng từ khóa, đó là khoảng 46 trong 57 nhận định ở phía cũ và 52 trong 57 ở phía mới.
- **Bản chính sai nhiều hơn bản Instruct ở cả hai phía:** 27/33 và 29/33, so với 30/76 và 28/70.
- **Một lỗi chỉ có ở phía mới của bản chính: gọi nhầm tên dòng.** 11 nhận định (3 câu khác nhau, lặp lại qua các tháng)
  viết "lợi nhuận hoạt động 7.887 tỷ đồng" cho dòng lưu chuyển tiền từ hoạt động kinh doanh của VNM, và "lợi nhuận hoạt
  động 40.061 tỷ đồng" cho dòng tổng thu nhập hoạt động của TCB. Ở phía cũ, không nhận định được chấm nào của bản chính
  nhắc hai con số này.
  Chưa thể nói thay đổi gây ra lỗi này, vì chỉ chạy lại cũng làm câu trả lời đổi (xem phép so phụ).
- **Hai mức nhãn không nhất quán:** 5 trong 11 nhận định trên được chấm "trái với bằng chứng", 6 nhận định còn lại
  được chấm "thiếu căn cứ". Cả hai mức đều tính là không có căn cứ nên thước đo chính không đổi, nhưng dòng "trái với
  bằng chứng" (1 và 5) không nên đọc như một khác biệt thật.
- **Số nhận định có căn cứ giảm** từ 52 xuống 46.
- **Hướng dự đoán:** bản chính đổi hướng ở 7 trong 29 mẫu (UP 25 → 21, ABSTAIN 2 → 6, DOWN 2 → 2); bản Instruct đổi ở 6
  trong 29 mẫu (UP 26 → 25, DOWN 1 → 2, ABSTAIN 2 → 2).
- **Lợi ích phụ: lời nhắc ngắn hơn.** Ở phía cũ có 7 lượt quyết định cuối (5 của bản chính, 2 của bản Instruct) mà lời
  nhắc cộng đầu ra vượt cửa sổ 4.096 token; ở phía mới không có lượt nào. Lời nhắc dài nhất giảm từ 3.905 xuống 3.778
  token.

### Phép so phụ: bản chính chạy lại trên Ollama 0.40.24

- Trên 29 mẫu, **8 mẫu đổi hướng dự đoán** so với run đã khóa (Ollama 0.40.21). Trong 168 lượt gọi có 91 lượt mà yêu cầu
  giống hệt run đã khóa, và chỉ 28 lượt trong đó trả lời giống hệt từng ký tự.
- **Khác biệt này không quy được cho phiên bản Ollama.** Quy tắc 7 giả định như vậy, nhưng giả định đó không đứng: máy
  khởi động lại giữa chừng nên có một lượt gọi được trả lời hai lần trên cùng bản 0.40.24, cùng yêu cầu, temperature 0 và
  seed 42. Hai câu trả lời có ba nhận định và thái độ giống nhau nhưng câu tóm tắt khác nhau. Chỉ có một cặp như vậy nên
  chưa biết hai lần chạy cùng phiên bản lệch nhau bao nhiêu.
- **Hệ quả:** số mẫu đổi hướng do dòng tỷ đồng (7 và 6 trên 29) không lớn hơn số mẫu đổi hướng khi chỉ chạy lại (8 trên
  29). Khoảng tin cậy bootstrap trong các tài liệu 66, 70 và 73 đo dao động giữa các tháng, không đo dao động giữa hai lần
  chạy. Tài liệu 04 đã định lặp suy luận để đo dao động này; pipeline cuối chưa làm.
- **Đọc lại ngày 26/12/2026 ([tài liệu 78](78-rerun-noise.md)):** mức dao động khi chỉ chạy lại trên cùng bản 0.40.24
  đã được đo. Ở bản chính, 1 trong 24 hướng HAF đổi; ở bản Instruct, không hướng nào trong 13 hướng HAF đổi.
  - 8 mẫu đổi hướng ở trên vì thế không phải là mức dao động của một lần chạy lại. Khác biệt đó đi cùng việc đổi bản
    Ollama từ 0.40.21 sang 0.40.24, dù chưa tách được yếu tố nào gây ra.
  - Câu "hệ quả" ở trên dùng sai thước so. Hai phía của so sánh chính đều chạy trên 0.40.24, nên 7 và 6 mẫu đổi hướng
    do dòng tỷ đồng là lớn hơn mức dao động chạy lại.
  - Lỗi gọi nhầm tên dòng ở phía mới của bản chính (11 nhận định) cũng khó là do chạy lại.
  - Kết luận theo quy tắc đặt trước (chưa kết luận, không đưa vào HAF) không đổi.

### Dùng thế nào

- **Không đưa vào HAF.** Lời nhắc ngắn hơn là lợi ích thật nhưng nhỏ, và không đủ để đổi một phần của hệ thống đã khóa.
- **Lỗi "11,793 tỷ" vẫn chưa được thử.** Lỗi này không xuất hiện trên validation ở cả hai phía. Muốn thử phải chạy trên
  test, mà thay đổi thăm dò không chạy trên test. Bước sửa dạng số sau khi model trả lời (tài liệu 74) vẫn là cách xử lý
  lỗi đó.

### Nhãn và những điểm khác với dự định

- **Nhãn AI**, do các agent Claude chấm, không phải nhãn của người. Phiếu có 208 mục, chia ba phần, hai lượt chấm.
- **Mức khớp:** 197/208 mục (94,7%) trên bốn nhãn; 208/208 về có hay không có căn cứ. Cả 11 mục lệch đều là "thiếu căn
  cứ" so với "trái với bằng chứng". Agent thứ ba chấm 11 mục này trộn với 11 mục khác, chọn "thiếu căn cứ" cho cả 11, và
  khớp hai lượt đầu ở 10 trong 11 mục trộn thêm.
- **Hai lượt chấm không độc lập về thống kê.** 38 trong 208 ghi chú giống nhau từng chữ (28 ở phần ba), dù nhật ký cho
  thấy không agent nào mở thư mục của agent khác và hai lượt chạy cùng lúc. Cùng một model đọc cùng một mục thì dễ sai
  giống nhau, nên mức khớp cao không chứng minh nhãn đúng.
- **Máy khởi động lại** lúc 13:21 UTC ngày 24/12/2026, khi đang chạy tháng thứ tư ở phía mới của bản chính. Tháng đó
  được chạy lại từ đầu; run dở (3 lượt gọi) được giữ nguyên.
- **Đếm lại độc lập** từ file thô, không dùng mã của dự án, cho cùng các con số ở hai bảng trên. Mọi lượt gọi của cả bốn
  phía đều đúng lược đồ (168/168).

Run đã niêm phong trong `outputs/final-statement-units/`: bảng chấm `20261224T144316Z-f2af5d3c`, nhãn
`20261224T144827Z-75233005`, đánh giá `20261224T145130Z-c14ca1fa`.

## Giới hạn biết trước

- Chỉ 29 mẫu của 5 công ty, và nhận định lặp lại nhiều qua các tháng, nên khoảng tin cậy sẽ rộng.
- Chỉ xét nhận định có trích dòng BCTC, mà cách viết mới có thể làm đổi việc model trích dòng nào. Điều kiện về số nhận định
  có căn cứ ở mục 5 là để tránh kết luận nhầm vì lý do này.
- Người chấm thấy dòng bằng chứng viết theo hai kiểu, dù không được cho biết kiểu nào là mới.
- Việc này làm sau khi đã xem kết quả test, nên chỉ là thăm dò. Kết quả đã khóa giữ nguyên, và thay đổi này không chạy trên
  test.

## Lệnh

```powershell
.\run.ps1 final-statement-units --build <run validation của bản chính> --side base
.\run.ps1 final-statement-units --build <run phía cũ> --side fixed
.\run.ps1 final-statement-units --replay <run>
.\run.ps1 final-statement-units --sheet <các run phía mới, cách nhau dấu phẩy>
.\run.ps1 final-statement-units --labels <run bảng> --first a.csv --second b.csv --third c.csv
.\run.ps1 final-statement-units --evaluate <run nhãn>
```
