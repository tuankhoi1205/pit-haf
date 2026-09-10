# Bài 4 — MA Crossover và backtest t+1

Mốc này thêm baseline giao dịch B1. Chiến lược dùng hai đường trung bình động:

```text
MA nhanh > MA chậm  → mục tiêu có vị thế cổ phiếu
MA nhanh ≤ MA chậm  → mục tiêu giữ tiền mặt
```

Cấu hình được khóa trong prototype: MA 50/100, phí giao dịch giả định 0,15% mỗi
lệnh, chi phí bán bổ sung giả định 0,10%, lô 100 cổ phiếu. Đây là giả định thực
nghiệm có thể tái lập, chưa phải tuyên bố về biểu phí chính xác của một công ty
chứng khoán hay nghĩa vụ thuế tại mọi thời điểm.

## Chống look-ahead

Tín hiệu được tính sau khi biết giá đóng cửa ngày `t`. Nó không được thực hiện ở
giá đóng cửa ngày `t`; thay đổi vị thế chỉ diễn ra tại giá mở cửa của phiên giao
dịch kế tiếp trong dữ liệu.

```text
close[t]
   → tính MA và tín hiệu
   → nến t khả dụng từ ngày kế tiếp
   → execute tại open của phiên t+1
```

Mỗi giao dịch lưu `signal_session`, `signal_available_at` và
`execution_session`. Backtest dừng nếu tín hiệu chưa khả dụng trước phiên thực
hiện. Số vi phạm PiT hợp lệ phải bằng 0.

## Các metric

- Total return: thay đổi giá trị danh mục từ đầu đến cuối.
- Sharpe: trung bình lợi nhuận ngày chia độ lệch chuẩn, nhân căn 252; hiện chưa
  trừ lãi suất phi rủi ro.
- Maximum drawdown: mức giảm lớn nhất từ đỉnh trước đó của equity curve.
- Trade count: số lệnh BUY/SELL thực sự được thực hiện.
- MA minus Buy & Hold: chênh lệch lợi nhuận B1 so với B0 trên cùng khoảng.

Giá trị cuối kỳ là NAV: tiền mặt cộng giá trị cổ phiếu theo giá đóng cửa cuối.
Nếu cuối kỳ vẫn còn cổ phiếu, hệ thống chưa giả lập lệnh bán bắt buộc.

## Vì sao B1 có thể thua B0?

MA phải chờ đủ 100 phiên mới có tín hiệu, có thể vào muộn, thoát sau khi xu hướng
đã đảo chiều và chịu chi phí giao dịch. Mục tiêu của baseline không phải luôn tạo
lợi nhuận cao, mà là cung cấp một đối chứng có quy tắc, tái lập được và không nhìn
tương lai.

## Câu nói khi báo cáo

> Em triển khai MA Crossover 50/100 làm baseline định lượng. Tín hiệu tại cuối
> ngày t chỉ được khớp ở giá mở cửa phiên kế tiếp; danh mục tuân thủ lô 100 và
> các giả định chi phí được khóa trước. Hệ thống báo cáo return, Sharpe, drawdown,
> giao dịch và kiểm tra thời gian để so sánh công bằng với Buy & Hold.
