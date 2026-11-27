# 60 — Bộ giải BCTC v0.2: sửa lỗi theo probe và kiểm tra trên nhóm giữ lại

Ngày 27/11/2026. Tài liệu 59 cho thấy quy tắc v0.1 chỉ tìm được bộ BCTC ở 14/75
PDF. v0.2 sửa các cơ chế đã tìm ra, rồi được khóa trước khi chạy nhóm mã giữ lại.
Không gọi model, không OCR, không tạo nhãn người.

```powershell
.\run.ps1 statement-probe-v02 --build
.\run.ps1 statement-probe-v02 --replay outputs/statement-probes-v02/<run-id>
```

## Chia nhóm trước khi viết mã

Trước khi viết v0.2, 75 PDF của probe được chia theo mã:

- **Phát triển** (43 PDF): ACB, DPM, FPT, GAS, HPG, MWG, VNM — các mã đã được mở
  trang khi phân tích lỗi v0.1 và được dùng để viết v0.2.
- **Giữ lại** (32 PDF): BID, PNJ, REE, SSI, TCB — không mở trang nào khi viết v0.2,
  chỉ chạy một lần sau khi khóa. Đếm tổng hợp v0.1 của các mã này đã được thấy,
  nên đây là nhóm giữ lại một phần, không phải tập test hoàn toàn mới.
- **Hồi quy 2024** (3 PDF): FPT/HPG/VCB 2024 của tài liệu 58, so từng ô với v0.1.

Bản ghi chia nhóm và bản ghi khóa (hash của mọi file policy/mã) được lưu local
trước lượt build niêm phong; lượt build hoàn chỉnh đầu tiên là kết quả báo cáo.

## Thay đổi (module mới, v0.1 giữ nguyên để replay)

| Thành phần | Thay đổi | Nguồn phát hiện |
|---|---|---|
| Parser ô v0.13 (`pdf_tables_v13.py`) | So từ đơn vị tiền **kèm dấu**: “ĐỘNG”, “dòng” không còn bị đọc là “đồng” | HPG 2021 |
| | Header kỳ tương đối “Số cuối năm/Số đầu năm”, “Năm nay/Năm trước”: năm lấy từ **một** ngày cuối năm tài chính có cụm “tại ngày/kết thúc ngày” phía trên header cùng vùng bảng (hoặc từ đúng một vùng bảng khác cùng trang); cột số đầu năm giữ `year=None`; không có mốc thì mọi cột giữ `year=None` | DPM 2022, FPT 2018 |
| | Dòng số không có nhãn được nhận dòng chữ cách nó dưới một chiều cao chữ phía trên/dưới (dòng tổng phụ căn giữa) | FPT 2021 |
| | Cụm chỉ gồm mã thuyết minh (“V.1”, “IV.2(a)”) không được coi là nhãn | VNM 2022 |
| Định vị trang v0.2 (`statement_pages_v02.py`) | Giữ nguyên quy tắc v0.1, chỉ đổi sang parser v0.13 | — |
| Bộ giải v0.2 (`metric_resolution_v02.py`) | Khi dòng tổng in công thức **chứa mọi mã của đẳng thức mẫu** (ví dụ `70 = 50 + 60 + 61 + 62`), kiểm theo công thức in bằng mã số; còn lại giữ đẳng thức mẫu v0.1 | VNM 2022 |

Danh mục chỉ tiêu v0.1 không đổi. Tất cả quy tắc là cơ chế chung của mẫu biểu
và hình học, không có bảng đáp án theo mã, năm, trang hoặc giá trị.

## Kết quả (run `20261127T083123Z-26fdba9d`, build và replay khớp)

| Nhóm | Tài liệu | Tìm được bộ BCTC v0.1 → v0.2 | Đẳng thức đạt v0.1 → v0.2 | Đẳng thức sai v0.2 |
|---|---:|---:|---:|---:|
| Phát triển | 43 | 8 → **23** | 14 → 74 | 0 |
| Giữ lại | 32 | 6 → **9** | 16 → 26 | 0 |
| Hồi quy 2024 | 3 | 3 → 3 | — | 0 |

- Hồi quy 2024: mọi dòng đã giải ở tài liệu 58 trùng **đúng ô vật lý** (cùng file,
  trang, word ID của giá trị).
- Nhóm giữ lại: ba tài liệu mới tìm được đều là TCB (2017, 2022, 2025). PNJ, REE,
  SSI và BID vẫn chưa tìm được bộ BCTC nào.
- Lý do chính còn lại ở nhóm giữ lại là **header có kỳ nhưng không gán được đơn
  vị** (12 tài liệu: PNJ 3, REE 5, SSI 4), một cơ chế khác với các lỗi đã sửa.
  Nhóm phát triển còn chủ yếu thiếu một loại báo cáo trong khối (12 tài liệu).
- Dòng giải được trên 9 tài liệu giữ lại tìm được: tổng tài sản, nợ phải trả, vốn
  chủ, tổng nguồn vốn, LNST, LCTT HĐKD đều 9; tổng thu nhập hoạt động 8; lưu chuyển
  thuần và tiền cuối năm 7. Trên 23 tài liệu phát triển: doanh thu thuần 18, LCTT
  HĐKD 18, tổng tài sản 17, LNST 9.

Điểm chính: các sửa lỗi **giữ được tính nhất quán** (không đẳng thức nào sai ở
nhóm nào) và **cải thiện mạnh trên tài liệu dùng để viết chúng**, nhưng **chỉ cải
thiện ít trên nhóm giữ lại** vì các mã đó gặp lỗi khác. Đây là bằng chứng cụ thể
rằng độ phủ trên tập phát triển phóng đại khả năng tổng quát; không được báo cáo
con số 23/43 như hiệu năng chung.

## Giới hạn

- Đẳng thức đạt là nhất quán nội bộ, không phải câu trả lời đúng hay fact đã duyệt.
- Nhóm giữ lại chỉ có 5 mã và lệch về TCB (14/32); đếm v0.1 của nhóm này đã được
  thấy trước. Sau lượt này, lỗi đơn vị của PNJ/REE/SSI đã được nhìn thấy: sửa nó ở
  v0.3 sẽ biến cả 75 PDF thành dữ liệu phát triển và cần tài liệu mới để kiểm tra.
- Chưa có OCR cho 123 PDF không lớp chữ; chế độ hiện tại, strict vẫn 0.
- Quy tắc neo kỳ giả định năm tài chính kết thúc 31/12; báo cáo kỳ khác bị bỏ qua.

Số đếm, checksum và kiểm thử ở
[data card](../../data/development/statement-probe-v0.2/DATA_CARD.md).
