# Định vị BCTC và giải chỉ tiêu VAS — v0.1

Ngày 27/11/2026. Dùng cùng 48 source rows của chốt kiểm tra ô: 24 câu
hiện tại có bổ sung năm 2024 và 24 câu PiT strict. Đọc lại ba PDF đã ghim
(một báo cáo năm 2024 mỗi doanh nghiệp FPT/HPG/VCB) từ raw blob và catalog
corpus v0.5. Không gọi model, OCR, nguồn mới hoặc đáp án tham chiếu.

| Chế độ | Đã giải, chờ đối chiếu | Ngoài phạm vi ô | Không có nguồn qua gateway | Fact đã duyệt |
|---|---:|---:|---:|---:|
| Hiện tại | 12 câu (18/18 khía cạnh) | 12 | 0 | 0 |
| PiT strict | 0 | 12 | 12 | 0 |

Khối BCTC hợp nhất được chọn: FPT trang 146–154, HPG trang 99–107, VCB
trang 66–68 (VCB in hai trang trên một trang PDF). Tổng cộng 36 trang được
dựng hình học và 475 trang lớp chữ catalog được quét để lọc trước. Tối đa
5 trang bảng/166 ô được xét mỗi câu; baseline cũ dùng ≤3 trang và ≤8 ô cho
model, nên đây không phải so sánh cùng chi phí.

Cơ sở khớp 18 khía cạnh: mã số + nhãn 9, mã số + nhãn ghép dòng phía trên 3,
chỉ nhãn với mẫu ngân hàng 6. Kiểm đẳng thức: đạt 19, không áp dụng 4,
chưa kiểm được 1, sai 0. Trường hợp chưa kiểm được là HPG, nơi PDF in mã số
`300` cho dòng vốn chủ sở hữu trong khi công thức trên nhãn ghi `400 = 410`;
không sửa số liệu hay mã số của nguồn.

So với chốt kiểm tra cũ trên 12 câu dạng bảng: 9 câu bị chặn, 1 câu qua kiểm
tra và 2 câu thiếu context đều có ứng viên mới; ô cũ trùng ô chính mới ở 5 câu,
trùng dòng hỗ trợ ở 2 câu và khác ô ở 3 câu. Mười hai câu về tăng trưởng, kế
hoạch, rủi ro và phân khúc ở ngoài phạm vi một dòng BCTC.

Build và replay khớp toàn bộ archive từ PDF gốc và catalog đã ghim. Kết quả
không phụ thuộc thứ tự ô đầu vào (kiểm ba thứ tự mỗi câu). Thêm 35 test;
nhóm 114 test liên quan đạt local, Ruff đạt; full suite chạy trên GitHub
Actions của commit phát hành. Không ghi review DB thật.

verified_facts=[], prediction=ABSTAIN, independent_gold=false,
semantic_accuracy=null. Quy tắc được viết khi đã đọc chính các case này;
các đếm trên là độ phủ development, không phải accuracy hay khả năng tổng
quát. Strict cohort vẫn 0.

Git giữ code/config/tài liệu và metadata nhỏ; PDF, bảng, kết quả từng case,
phiếu đối chiếu và log ở `outputs/` local. Chủ dự án tự đồng bộ lên Drive.
Xem [thiết kế và giới hạn](../../../docs/research/58-concept-statement-resolution.md).
