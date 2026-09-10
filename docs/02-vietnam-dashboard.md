# Bài 2 — Baseline Buy & Hold và frontend Việt Nam

Mốc này nối `VietnamMarketDataProvider` vào giao diện. Người dùng chọn một mã
Việt Nam, khoảng ngày và vốn ban đầu; hệ thống tải đồng thời cổ phiếu và VNINDEX.

## Luồng dữ liệu

```text
Input giao diện
    → VietnamMarketDataProvider
    → dữ liệu cổ phiếu + VNINDEX đã kiểm tra
    → giao các phiên chung
    → Buy & Hold, VNINDEX return và alpha
    → biểu đồ chuẩn hóa + bảng dữ liệu + cảnh báo thời gian
```

`compare_buy_and_hold()` dùng các phiên có mặt trong cả hai chuỗi. Điều này giúp
hai mức lợi nhuận có cùng điểm đầu và điểm cuối. Hai đường được chuẩn hóa về 100
vì giá cổ phiếu là VND, còn VNINDEX là điểm và không thể vẽ trực tiếp cùng thang.

Alpha ở mốc này là:

```text
Alpha = lợi nhuận Buy & Hold cổ phiếu − lợi nhuận VNINDEX
```

Đây là baseline mô tả, chưa phải backtest giao dịch. Nó chưa mô hình hóa phí,
thuế, trượt giá, kích thước lô hoặc thời điểm khớp lệnh.

## Điều cần hiểu về Point-in-Time

Frontend chỉ cắt dữ liệu theo `session_date`. Một nến ngày không được coi là có
sẵn trước khi phiên kết thúc, và `session_date` chưa cho biết `available_at`.
Vì vậy giao diện ghi rõ mức kiểm soát hiện tại thay vì báo PiT PASS.

## Tự kiểm tra

1. Vì sao cần giao hai chuỗi theo phiên chung trước khi tính alpha?
2. Vì sao biểu đồ bắt đầu ở 100 thay vì vẽ giá FPT và điểm VNINDEX trực tiếp?
3. Vì sao mốc này chưa được gọi là một backtest?
4. Nếu biết giá đóng cửa ngày `t`, giao dịch sớm nhất hợp lệ nên ở thời điểm nào?

Khi báo cáo: “Em đã tách phần tính baseline khỏi giao diện, so sánh cổ phiếu với
VNINDEX trên đúng các phiên chung và viết kiểm thử cho phép tính. Kiểm soát hiện
tại mới ở mức ngày giao dịch; mốc tiếp theo sẽ mô hình hóa thời điểm dữ liệu có
sẵn và thời điểm quyết định.”
