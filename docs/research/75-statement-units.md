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
