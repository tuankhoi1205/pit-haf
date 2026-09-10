# Bài 3 — Point-in-Time Guard đầu tiên

Mốc này thêm thành phần PiT đầu tiên vào dự án. Nó trả lời câu hỏi: tại thời
điểm ra quyết định, những nến ngày nào đã thực sự được phép sử dụng?

## Chính sách khả dụng

Phiên giao dịch ngày `T` được gắn:

```text
event_time     = ngày T
available_at   = 00:00 ngày T+1, múi giờ Asia/Ho_Chi_Minh
```

Đây là quy tắc bảo thủ và tái lập được. Nó không cố khẳng định chính xác phút
nguồn KBS công bố nến, nhưng bảo đảm không dùng giá đóng cửa trước khi ngày giao
dịch kết thúc.

## Điều kiện cốt lõi

```text
available_at <= decision_at
```

`daily_bar_snapshot()` gắn `available_at`, loại các dòng chưa khả dụng, ghi số
dòng bị loại và kiểm tra lại điều kiện trên trước khi trả dữ liệu cho baseline.

Frontend đặt `decision_at` vào 00:00 ngày sau ngày kết thúc mà người dùng chọn.
Kết quả audit gồm thời điểm quyết định, thời điểm khả dụng mới nhất, số dòng đầu
vào, số dòng hợp lệ và số dòng tương lai bị loại.

## Giới hạn phạm vi

PiT PASS hiện chỉ có nghĩa là **không có nến giá tương lai trong snapshot**. Nó
chưa kiểm soát:

- ngày và giờ công bố báo cáo tài chính hoặc tin tức;
- các lần sửa đổi tài liệu trong lịch sử;
- tri thức tương lai đã nằm trong trọng số LLM;
- memory, tool call hoặc thông điệp giữa các agent;
- thời điểm khớp lệnh và dữ liệu thực sự có tại sàn.

Vì vậy không được trình bày đây là PiT-HAF hoàn chỉnh.

## Câu nói khi báo cáo

> Em đã triển khai Point-in-Time Guard đầu tiên cho dữ liệu giá ngày. Mỗi nến
> được gắn event time và available time; trước khi tính baseline, hệ thống chỉ
> trả các dòng có available time không vượt quá decision time. Audit này mới bao
> phủ dữ liệu giá, còn tài liệu, LLM và giao tiếp agent sẽ được mở rộng ở các mốc
> sau.

## Tự kiểm tra

1. Vì sao `session_date` và `available_at` không phải cùng một khái niệm?
2. Nến ngày 05/01 được phép dùng từ thời điểm nào theo chính sách hiện tại?
3. Vì sao PiT PASS của nến giá chưa chứng minh toàn hệ thống không nhìn tương lai?
