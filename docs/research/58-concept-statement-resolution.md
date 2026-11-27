# 58 — Định vị BCTC hợp nhất và giải chỉ tiêu VAS tất định

Ngày 27/11/2026. Chốt kiểm tra ở tài liệu 57 chặn 9 lựa chọn ô và ghi
14/24 câu hiện tại không có context, nhưng chưa sửa nguyên nhân. Nhánh
`concept-cell-review` sửa ở tầng **nguồn và chỉ tiêu**: đọc lại PDF gốc,
tìm đúng bộ báo cáo tài chính hợp nhất, rồi chọn dòng chỉ tiêu bằng hợp
đồng chung của mẫu biểu VAS (mã số + tên chỉ tiêu + đẳng thức kế toán).
Không gọi LLM, không huấn luyện, không tạo nhãn người.

```powershell
.\run.ps1 concept-cell-review --build
.\run.ps1 concept-cell-review --replay outputs/concept-cell-reviews/<run-id>
```

## Nguyên nhân đã chẩn đoán từ các archive cũ

Đọc lại context, bảng và word box đã lưu của run `panel-caption-coverage`
và `guarded-cell-reviews` cho thấy lỗi chủ yếu nằm trước bước chọn ô:

1. **Trang bảng cân đối bị loại.** Header có cột tiêu đề `TÀI SẢN`/`NGUỒN VỐN`
   hoặc hai cột ngày `31/12/2024` và `1/1/2024` (cùng năm 2024) không qua bộ
   nhận header cũ. FPT-assets vì vậy không có context; HPG-assets chỉ nhận
   được ô "biến động phải trả" trong báo cáo lưu chuyển tiền tệ.
2. **Hai trang in trên một trang PDF.** Ở VCB, nửa phải trang 66 chứa tổng
   tài sản/nợ phải trả, nửa phải trang 68 chứa tiền cuối năm; header nửa phải
   nằm cùng dòng với tiêu đề nửa trái nên bị bỏ.
3. **Nhãn ngắt dòng.** Giá trị có thể nằm ở dòng cuối của nhãn
   (`LƯU CHUYỂN TIỀN THUẦN TỪ HOẠT ĐỘNG` / `KINH DOANH 20 …`) hoặc dòng đầu;
   chỉ số cột STT của nửa trang bên cạnh còn chen vào làm cắt nhãn.
4. **Ký hiệu chiều dòng tiền** `từ/(cho)` bị hiểu là tỷ lệ nên dòng lưu
   chuyển tiền thuần từ hoạt động kinh doanh của VCB bị loại.
5. **Câu hỏi có nhiều ô cùng hợp lệ** (lợi nhuận trước/sau thuế, doanh thu
   gộp/thuần) nên chọn một ID từ danh sách dễ phụ thuộc thứ tự.

## Thành phần mới (đều có version, không sửa module/run cũ)

| Thành phần | Tệp | Vai trò |
|---|---|---|
| Parser ô v0.12 | `src/pit_haf/data/pdf_tables_v12.py`, `configs/table_cells_v0_12.json` | Header theo từng đoạn ngang của dòng; nhận cột tiêu đề BCĐKT; cột ngày cuối năm tài chính (31/12) mới gán năm, ngày khác `year=None`; gắn cột `Mã số`; biên vùng bảng theo chồng lấn dọc; dòng nối tiếp quét trong vùng bảng; dòng nhãn phía trên chỉ ghi **ứng viên** (`label_prefix_lines`); `từ/(cho)` không là tỷ lệ |
| Định vị trang | `src/pit_haf/data/statement_pages.py`, `configs/statement_pages_v0_1.json` | Lọc trước bằng lớp chữ catalog (tên báo cáo + năm), xác nhận bằng **tiêu đề riêng phía trên header** của từng vùng bảng; chỉ cho kế thừa trong cùng trang, trái sang phải, cùng nhãn cột và đơn vị; chọn khối liên tục đầu tiên có đủ BCĐKT/KQKD/LCTT hợp nhất rồi dừng |
| Danh mục chỉ tiêu | `src/pit_haf/data/financial_concepts.py`, `configs/financial_concepts_v0_1.json` | 24 chỉ tiêu theo mẫu B01/B02/B03-DN (Thông tư 200/2014/TT-BTC) và tên chỉ tiêu tổ chức tín dụng (Thông tư 49/2014/TT-NHNN); khớp **chính xác** nhãn đã chuẩn hóa sau khi bỏ công thức in, chú thích thuyết minh và số thứ tự |
| Bộ giải | `src/pit_haf/verification/metric_resolution.py` | Câu hỏi → khía cạnh; ô → chỉ tiêu; kiểm đẳng thức; chạy trên ba thứ tự đầu vào và báo lỗi nếu kết quả khác nhau |
| Runner | `src/pit_haf/research/concept_cell_review.py`, `configs/concept_cell_review_v0_1.json` | Seal, replay, phiếu đối chiếu cho người dùng |

Quy tắc ra quyết định:

- Mẫu có cột `Mã số`: chỉ tiêu cần **mã số đúng và nhãn khớp alias**. Nhãn ghép
  với dòng phía trên chỉ được dùng khi mã số đã khớp (`line_code_and_reconstructed_label`).
  Mã số khớp nhưng nhãn không khớp chỉ được dùng làm số hạng đẳng thức, không
  làm câu trả lời. Mã số in khác mã trong công thức in trên nhãn, ví dụ
  `VỐN CHỦ SỞ HỮU (400 = 410)` với mã số `300`, thì không dùng dòng đó.
- Mẫu không có mã số (ngân hàng): chỉ khớp nhãn nguyên văn của dòng giá trị.
- Cùng chỉ tiêu có hai giá trị khác nhau → chặn. Ô có `-`, đơn vị riêng theo
  dòng hoặc cột không phải cuối năm tài chính → chặn.
- Đẳng thức: tổng tài sản = tổng nguồn vốn; nguồn vốn = nợ phải trả + vốn chủ;
  doanh thu thuần = doanh thu − giảm trừ và LNST = LNTT − thuế (chỉ mẫu có mã số);
  lưu chuyển thuần = HĐKD + đầu tư + tài chính; tiền cuối kỳ = lưu chuyển thuần
  + đầu kỳ (+ chênh lệch tỷ giá nếu có). Đẳng thức sai chặn khía cạnh liên quan;
  thiếu số hạng thì ghi “chưa kiểm được”, không coi là đạt.
- Câu về tăng trưởng, kế hoạch, rủi ro, phân khúc được ghi
  `outside_cell_resolution_scope`: cần đoạn văn hoặc phép tính dẫn xuất, không
  phải một dòng BCTC.

## Kết quả development (run `20261127T040812Z-320f0e63`)

Cùng 48 source rows của chốt kiểm tra: 24 câu hiện tại có bổ sung năm 2024 và
24 câu PiT strict. Không gọi model (`generation_calls=0`).

| Chế độ | Đã giải, chờ đối chiếu | Ngoài phạm vi ô | Không có nguồn qua gateway | Fact đã duyệt |
|---|---:|---:|---:|---:|
| Hiện tại | 12 câu (18/18 khía cạnh) | 12 | 0 | 0 |
| PiT strict | 0 | 12 | 12 | 0 |

- Cơ sở khớp của 18 khía cạnh: mã số + nhãn 9, mã số + nhãn ghép dòng trên 3,
  chỉ nhãn (VCB) 6. Ba khía cạnh VCB đến từ nửa phải trang (kế thừa cùng trang).
- 24 lượt kiểm đẳng thức: đạt 19, không áp dụng vì mẫu không có mã số 4,
  chưa kiểm được 1 (HPG: nguồn vốn = nợ + vốn chủ, vì PDF in mã số `300` cho
  dòng vốn chủ sở hữu). Không có đẳng thức sai.
- So với chốt kiểm tra cũ trên 12 câu dạng bảng: 9 câu bị chặn, 1 câu qua kiểm
  tra và 2 câu thiếu context đều có ứng viên mới. Ô cũ trùng ô chính mới ở 5 câu,
  trùng dòng hỗ trợ ở 2 câu (HPG-revenue cũ là doanh thu gộp, mới là doanh thu
  thuần; FPT-cash cũ là lưu chuyển thuần trong năm), khác ô ở 3 câu
  (HPG-assets, VCB-assets, VCB-cash).
- Ngân sách khác baseline: tối đa 5 trang bảng và 166 ô được xét mỗi câu (baseline
  ≤3 trang, ≤8 ô cho model), 36 trang được dựng hình học trên ba PDF và 475 trang
  lớp chữ catalog được quét. Đây không phải so sánh cùng chi phí.

Mỗi ứng viên giữ trang, word ID/bbox của nhãn, giá trị, cột kỳ, đơn vị, mã số,
tiêu đề vùng bảng và cơ sở kế thừa. `REVIEW_PACKET.md` trong run liệt kê từng số
kèm đường dẫn trang PDF để chủ dự án tự đối chiếu; phiếu này không ghi vào DB.

## Không được diễn giải quá mức

- Quy tắc được viết trong lúc đọc chính 24 case development và ba PDF này. Kết
  quả trên là **độ phủ trên tập phát triển**, không phải độ chính xác hay khả năng
  tổng quát; cần chạy trên PDF/doanh nghiệp/năm chưa dùng để thiết kế.
- `verified_facts=[]`, `prediction=ABSTAIN`, `independent_gold=false`,
  `semantic_accuracy=null`. Đẳng thức đạt cho thấy các số nhất quán với nhau trong
  cùng cột, không chứng minh đúng câu hỏi hay đúng ý người đọc.
- Mặc định phạm vi hợp nhất và năm tài chính kết thúc 31/12. Chưa có mẫu riêng cho
  công ty chứng khoán, bảo hiểm; báo cáo không có lớp chữ (cần OCR) chưa được quét.
- Strict cohort vẫn bằng 0 vì gateway chưa giao tài liệu đủ bằng chứng công bố lịch
  sử. Nhánh này không thay đổi điều đó và không loại trừ kiến thức tương lai trong
  trọng số LLM.
- Run phát triển đầu tiên `20261127T040106Z-ae089dd1` có cùng kết quả nhưng chưa
  có trường ngân sách và dùng tệp mã CRLF; được giữ nguyên và ghi là bản thay thế.

Chi tiết số đếm, checksum và kiểm thử ở
[data card](../../data/development/concept-review-v0.1/DATA_CARD.md).
