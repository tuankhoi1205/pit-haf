# Dynamic VN30 universe (2022–2025)

## Mục tiêu

Dataset này loại bỏ survivorship bias bằng cách dùng đúng thành phần VN30 có hiệu lực tại từng thời điểm. Tám kỳ bán niên tạo 240 dòng thành viên; hợp lịch sử lớn hơn 30 mã vì giữ cả cổ phiếu đã bị loại.

## File và cơ chế

- `data/universe/vn30_membership_history.csv`: một dòng cho mỗi mã trong mỗi kỳ.
- `src/pit_haf/data/vn30_universe.py`: loader nghiêm ngặt, kiểm tra đúng 30 mã mỗi kỳ, ngày công bố không sau ngày hiệu lực, không trùng mã và không chồng lấn kỳ.
- `active_members(records, as_of)`: trả đúng 30 mã đang có hiệu lực tại ngày giao dịch.
- `historical_union(records)`: trả toàn bộ mã từng xuất hiện để tải giá mà không bỏ sót mã đã bị loại.

## Nguồn và mức bằng chứng

Ưu tiên tài liệu danh sách do HOSE phát hành. Một số tài liệu lịch sử không còn được trang HOSE hiện tại lập chỉ mục nên manifest dẫn tới bản sao nguyên tài liệu trên Vietstock, FireAnt, Scribd hoặc Studocu và kèm một URL kiểm tra độc lập. Hai kỳ được dựng bằng danh sách kỳ trước cộng thay đổi chính thức được công bố; trường `evidence_level` phân biệt rõ cách dựng này.

Endpoint dữ liệu cuối ngày của HOSE không được dùng để suy ra lịch sử thành phần. Kiểm tra thực nghiệm cho thấy endpoint có thể lọc giá quá khứ theo một danh mục gần hiện tại, tạo survivorship bias.

## Quy tắc sử dụng trong thí nghiệm

1. Chọn ngày ra quyết định là ngày giao dịch.
2. Gọi `active_members` trước khi sinh dự báo.
3. Không tự lấp các khoảng cuối tuần/ngày nghỉ giữa hai kỳ; lịch giao dịch sẽ loại các ngày đó.
4. Chỉ dùng kỳ mới từ `effective_from`, dù danh sách đã được công bố sớm hơn.
5. Giữ `announcement_date` để kiểm toán và nghiên cứu phản ứng trước ngày hiệu lực, nhưng không coi kỳ mới là universe đang hoạt động trước ngày hiệu lực.

## Kiểm tra

```powershell
.\run.ps1 universe
.\run.ps1 test
```

Kết quả mong đợi: 8 kỳ, 240 dòng thành viên, 30 mã mỗi kỳ và 36 mã trong hợp lịch sử.
