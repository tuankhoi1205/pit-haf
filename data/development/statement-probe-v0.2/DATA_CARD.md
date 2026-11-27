# Bộ giải BCTC v0.2 trên probe có nhóm giữ lại

Ngày 27/11/2026. Parser ô v0.13, định vị trang v0.2, bộ giải v0.2 và danh mục chỉ
tiêu v0.1, khóa trước lượt build niêm phong. Cùng mẫu 75 PDF của probe v0.1 cộng
3 PDF hồi quy 2024. Không gọi model, OCR, nhãn hoặc đáp án tham chiếu.

Nhóm được chia theo mã trước khi viết v0.2: phát triển ACB, DPM, FPT, GAS, HPG, MWG,
VNM (43 PDF, đã mở trang khi phân tích lỗi); giữ lại BID, PNJ, REE, SSI, TCB (32 PDF,
không mở trang khi viết v0.2, nhưng đếm tổng hợp v0.1 đã được thấy).

| Nhóm | Tài liệu | Tìm được bộ BCTC v0.1 → v0.2 | Đẳng thức đạt v0.1 → v0.2 | Sai v0.2 |
|---|---:|---:|---:|---:|
| Phát triển | 43 | 8 → 23 | 14 → 74 | 0 |
| Giữ lại | 32 | 6 → 9 | 16 → 26 | 0 |
| Hồi quy 2024 | 3 | 3 → 3 | — | 0 |

Hồi quy 2024 giữ đúng ô vật lý của mọi dòng đã giải ở review v0.1. Ba tài liệu giữ
lại mới tìm được đều là TCB; PNJ, REE, SSI, BID vẫn 0. Lý do chính còn lại ở nhóm giữ
lại: header có kỳ nhưng không gán được đơn vị (12 tài liệu).

Build và replay khớp toàn bộ archive. Test mới cho parser v0.13, bộ giải v0.2 và
runner; nhóm test liên quan đạt local, Ruff đạt; full suite chạy trên GitHub Actions
của commit phát hành.

verified_facts=[], independent_gold=false, semantic_accuracy=null. Đẳng thức đạt là
nhất quán nội bộ. Kết quả nhóm phát triển không phải hiệu năng chung. Chế độ hiện
tại; strict vẫn 0. Git giữ code/config/tài liệu và metadata nhỏ; PDF, run và log ở
`outputs/` local. Xem [thiết kế, kết quả và giới hạn](../../../docs/research/60-statement-resolver-v02.md).
