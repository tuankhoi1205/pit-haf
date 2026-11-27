# 59 — Probe nhất quán kế toán trên tài liệu chưa dùng để viết quy tắc

Ngày 27/11/2026. Tài liệu 58 giải được 18/18 khía cạnh của 12 câu dạng bảng,
nhưng quy tắc được viết khi đã đọc chính ba PDF đó. Probe này kiểm tra quy tắc
**v0.1 đã khóa** trên các PDF khác trong corpus, bằng một thước đo không cần nhãn:
các dòng tìm được có thỏa đẳng thức của mẫu biểu hay không.

```powershell
.\run.ps1 statement-probe --build
.\run.ps1 statement-probe --replay outputs/statement-probes/<run-id>
```

## Đăng ký trước

Cấu hình `configs/statement_probe_v0_1.json` được ghi và băm trước lượt build đầu
tiên; lượt build hoàn chỉnh đầu tiên là kết quả báo cáo. Runner từ chối chạy nếu
policy parser, định vị trang hoặc danh mục chỉ tiêu khác hash v0.1. Sửa quy tắc sau
khi xem kết quả phải tạo version mới, và tập probe này khi đó trở thành dữ liệu
phát triển.

Quy tắc chọn mẫu trên catalog corpus v0.5 đã ghim, mỗi PDF bị loại có đúng một lý do:

- PDF `real_document`, có lớp chữ (chưa OCR);
- loại `annual_report` hoặc `financial_statement`, kỳ báo cáo là cả năm (`YYYY`);
- không phải báo cáo riêng lẻ (probe đo bộ báo cáo hợp nhất);
- loại các cặp mã–năm đã dùng phát triển: FPT/HPG/VCB 2024.

Năm cần đọc là kỳ báo cáo của tài liệu. Mười dòng cố định được giải cho mỗi tài
liệu: tổng tài sản, nợ phải trả, vốn chủ sở hữu, tổng nguồn vốn, doanh thu thuần,
tổng thu nhập hoạt động (ngân hàng), lợi nhuận sau thuế, lưu chuyển tiền thuần từ
HĐKD, lưu chuyển tiền thuần trong năm và tiền cuối năm. Mọi đẳng thức của danh mục
v0.1 được kiểm trên các trang của khối BCTC tìm được. Kết quả cũng được kiểm trên
ba thứ tự ô đầu vào.

## Kết quả (run `20261127T050655Z-dad2d5e2`)

Mẫu đăng ký có **75 PDF của 12 mã** (ACB, BID, DPM, FPT, GAS, HPG, MWG, PNJ, REE,
SSI, TCB, VNM; 2016–2025). Bị loại trước khi chạy: 123 PDF không có lớp chữ,
48 kỳ quý/bán niên, 10 loại tài liệu khác, 4 báo cáo riêng lẻ, 4 PDF trùng mã–năm
phát triển. Không gọi model; replay tính lại toàn bộ archive từ PDF gốc.

| Chỉ số | Kết quả |
|---|---:|
| Tìm được khối BCTC hợp nhất đủ BCĐKT/KQKD/LCTT | 14/75 (FPT 2, TCB 6, VNM 6) |
| Đẳng thức đạt | 30 |
| Đẳng thức **sai** | **0** |
| Chưa kiểm được (thiếu số hạng) | 32 |
| Không áp dụng (mẫu không có mã số) | 22 |
| Tài liệu có ít nhất một đẳng thức kiểm được, không có đẳng thức sai | 13/13 |

Độ phủ từng dòng trên 14 tài liệu tìm được: tổng tài sản 14, nợ phải trả 13,
vốn chủ sở hữu 13 (1 có hai giá trị mâu thuẫn), tổng nguồn vốn 11, tổng thu nhập
hoạt động (ngân hàng) 5, doanh thu thuần 0, lợi nhuận sau thuế 6, lưu chuyển tiền
thuần HĐKD 8, lưu chuyển thuần trong năm 7, tiền cuối năm 6.

Điểm chính: **khi đã tìm được dòng thì các dòng nhất quán với nhau** (không đẳng
thức nào sai), nhưng **độ phủ thấp**: phần lớn tài liệu dừng ở bước định vị trang,
và trong các tài liệu tìm được, dòng doanh thu và báo cáo kết quả kinh doanh hay bị
thiếu. Không được đọc 30/0 như độ chính xác câu trả lời.

## Phân tích lỗi (trợ lý thực hiện, không phải nhãn)

Đếm từ quyết định từng trang đã lưu trong run và lớp chữ catalog, cộng đọc trực
quan một số trang; tệp chi tiết nằm local ở
`outputs/local-probe-error-analysis-20261127T050655Z-dad2d5e2.json`.

| Nhóm | Số tài liệu | Nguyên nhân đã thấy |
|---|---:|---|
| Thiếu một hoặc hai loại báo cáo trong khối | 21 | 14 tài liệu có trang ngay sau khối bị lỗi đơn vị. Ở HPG 2021 đã xác nhận: bộ nhận đơn vị v0.9 bỏ dấu nên chữ “ĐỘNG” của dòng “LƯU CHUYỂN TIỀN TỪ HOẠT ĐỘNG KINH DOANH” ngay dưới header bị coi là đơn vị “đồng”, cả trang LCTT mất đơn vị |
| Không có header kỳ trên trang ứng viên | 24 | 20 tài liệu có trang số liệu dạng BCTC nhưng header ghi “Số cuối năm/Số đầu năm” hoặc “Năm nay/Năm trước”; năm chỉ nằm trong tiêu đề (“Tại ngày 31 tháng 12 năm …”). 4 tài liệu không có bảng số trong lớp chữ |
| Header không có đơn vị | 7 | Bộ nhận đơn vị không gán được đơn vị cho header nào; chưa phân tích riêng từng tài liệu |
| Header không có tiêu đề báo cáo riêng | 4 | Không tìm thấy tiêu đề báo cáo phía trên header trong biên vùng bảng; chưa phân tích riêng |
| Không có trang ứng viên trong lớp chữ | 3 | Lớp chữ không chứa tên báo cáo kèm năm |
| Có đủ ba loại nhưng không liền khối | 2 | Các báo cáo tách nhau bởi trang không đạt |

Trong 14 tài liệu đã định vị, “doanh thu thuần” không giải được ở tài liệu nào
(ngân hàng dùng “tổng thu nhập hoạt động”, giải được 5). Ở FPT 2021 đã thấy các dòng
tổng phụ (doanh thu thuần, lợi nhuận gộp, lợi nhuận sau thuế) có nhãn trên một dòng
chữ còn mã số và số liệu không nằm cùng dòng, nên parser không tạo ô; các tài liệu
khác chưa được phân tích riêng.

Các lỗi này **không được sửa trong v0.1**. Sửa bộ nhận đơn vị, hỗ trợ header không
có năm (lấy ngày từ tiêu đề có kiểm tra) và ghép dòng lệch đường cơ sở phải là
phiên bản mới; khi đó 75 tài liệu này trở thành dữ liệu phát triển và cần một tập
kiểm tra khác (ví dụ báo cáo đã OCR hoặc mã/năm mới).

## Giới hạn

- Đẳng thức đạt chỉ chứng minh các dòng nhất quán trong cùng cột và đơn vị; một
  lỗi đọc nhầm đồng thời cả hai vế vẫn có thể lọt, và đẳng thức không nói dòng đó
  trả lời câu hỏi nào.
- Mẫu chỉ gồm PDF có lớp chữ; 123 PDF không có lớp chữ (phần lớn là BCTC) cần OCR và chưa được đo.
- 75 tài liệu thuộc 12 mã, phân bố lệch (TCB 14, VNM 10); không đại diện cho toàn
  thị trường. Một số mã–năm có cả báo cáo thường niên và BCTC kiểm toán (TCB).
- Chế độ `exploratory_current`; không kiểm thời điểm công bố lịch sử. Strict vẫn 0.
- Hai lượt build trước bị dừng có chủ đích và được seal kèm ghi chú: lượt thứ nhất
  để ghi thêm quyết định từng trang, lượt thứ hai vì đọc lại toàn bộ PDF cho mỗi
  trang text (~141 GB). Quy tắc, policy và mẫu không đổi giữa các lượt.

Số đếm và checksum nằm ở
[data card](../../data/development/statement-probe-v0.1/DATA_CARD.md).
