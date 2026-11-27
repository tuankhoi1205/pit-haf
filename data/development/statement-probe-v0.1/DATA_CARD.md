# Probe nhất quán kế toán — v0.1

Ngày 27/11/2026. Chạy quy tắc v0.1 đã khóa (parser ô v0.12, định vị trang v0.1,
danh mục chỉ tiêu v0.1) trên mẫu PDF chọn bằng tiêu chí đăng ký trước, không dùng
để viết quy tắc. Không gọi model, OCR, nhãn hoặc đáp án tham chiếu.

Mẫu: 75 PDF có lớp chữ của 12 mã, 2016–2025, kỳ cả năm, không gồm báo cáo riêng
lẻ và không gồm FPT/HPG/VCB 2024. Loại trước khi chạy: 123 PDF không có lớp chữ,
48 kỳ quý/bán niên, 10 loại tài liệu khác, 4 báo cáo riêng lẻ, 4 PDF mã–năm phát triển.

| Chỉ số | Kết quả |
|---|---:|
| Tìm được khối BCTC hợp nhất đủ ba báo cáo | 14/75 |
| Đẳng thức đạt / sai | 30 / 0 |
| Chưa kiểm được / không áp dụng | 32 / 22 |
| Tài liệu có đẳng thức kiểm được và không có đẳng thức sai | 13/13 |

Dòng giải được trên 14 tài liệu: tổng tài sản 14, nợ phải trả 13, vốn chủ 13, tổng
nguồn vốn 11, tổng thu nhập hoạt động (ngân hàng) 5, doanh thu thuần 0, LNST 6,
LCTT HĐKD 8, lưu chuyển thuần trong năm 7, tiền cuối năm 6.

Phân tích lỗi do trợ lý thực hiện trên quyết định đã lưu và lớp chữ (không phải
nhãn): 21 tài liệu thiếu loại báo cáo, trong đó 14 có trang ngay sau khối bị lỗi
đơn vị (ở HPG 2021 đã xác nhận bộ nhận đơn vị v0.9 coi “ĐỘNG” là “đồng”); 24 tài
liệu không có header kỳ, trong đó 20 có trang số liệu với header “Số cuối năm/Năm
nay…” không chứa năm. Các lỗi không được sửa trong v0.1.

Build và replay khớp toàn bộ archive. Hai lượt build dừng có chủ đích được seal
kèm lý do (ghi thêm quyết định từng trang; tránh đọc lại PDF cho mỗi trang text);
quy tắc, policy và mẫu không đổi. Thêm 4 test; nhóm 118 test liên quan đạt local,
Ruff đạt; full suite chạy trên GitHub Actions của commit phát hành.

verified_facts=[], independent_gold=false, semantic_accuracy=null. Đẳng thức đạt
là nhất quán nội bộ, không phải độ chính xác câu trả lời. Chế độ hiện tại; strict
vẫn 0. Git giữ code/config/tài liệu và metadata nhỏ; PDF, run và log ở `outputs/`
local. Xem [thiết kế, kết quả và giới hạn](../../../docs/research/59-statement-identity-probe.md).
