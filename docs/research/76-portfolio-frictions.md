# 76. Danh mục với lô, biên độ và trượt giá (thăm dò)

## Vì sao làm

Mô phỏng danh mục đã đăng ký ở [tài liệu 64](64-final-evaluation.md) chỉ trừ phí và thuế. Nó mua
được một phần lẻ bất kỳ của cổ phiếu ở giá mở cửa và luôn bán được ở giá đóng cửa. Trên sàn thật
có bốn thứ nó bỏ qua:

- **Lô 100 cổ phiếu:** vốn nhỏ thì không mua nổi một lô của mã giá cao.
- **Biên độ trần/sàn:** giá mở cửa ở mức trần thì gần như không mua được; giá đóng cửa ở mức sàn thì
  không bán được.
- **Bước giá:** lệnh muốn khớp chắc thường phải trả hơn giá tốt nhất một vài bước giá.
- **Khối lượng:** vốn lớn thì lệnh chiếm một phần đáng kể khối lượng của phiên.

Đây là đề xuất P7 ở [tài liệu 69](69-improvement-proposals.md). Nó không gọi model và không đổi
lượt chạy nào.

## Tính chất

- **Thăm dò.** Quy tắc được viết sau khi đã đọc kết quả test. Kết quả ở đây không thay chỉ số danh
  mục đã đăng ký và không đổi kết luận về phân loại hướng giá.
- **Chính sách giữ nguyên:** mỗi câu trả lời UP mở một suất 1/N ở giá mở cửa phiên s0 và đóng ở giá
  đóng cửa phiên s4; DOWN và ABSTAIN giữ tiền mặt.
- **Quy tắc đặt trước khi tính:** tài liệu, cấu hình `configs/final_portfolio_frictions_v1_0.json`
  và mô-đun `final_portfolio_frictions.py` được commit trước khi mô-đun đọc một câu trả lời nào.

## Quy tắc

| Phần | Quy tắc |
|---|---|
| Lô | Chỉ mua số cổ phiếu là bội của 100. Suất không đủ một lô thì giữ tiền mặt |
| Biên độ | Trần và sàn là giá tham chiếu ±7%, trần làm tròn xuống và sàn làm tròn lên theo bước giá |
| Bước giá | 10 đồng dưới 10.000 đồng; 50 đồng từ 10.000 đến 49.950 đồng; 100 đồng từ 50.000 đồng |
| Mua | Giá mở cửa ở mức trần thì không mua. Ngược lại mua ở giá mở cửa cộng số bước giá trượt, không vượt trần |
| Bán | Bán ở giá đóng cửa trừ số bước giá trượt, không dưới sàn. Giá đóng cửa ở mức sàn thì chờ giá đóng cửa phiên sau, tối đa 5 phiên; phiên cuối vẫn ở sàn thì bán ở giá đó |
| Khối lượng | Lệnh mua không quá 10% khối lượng khớp của phiên đó, làm tròn xuống theo lô |
| Vốn | 100 triệu, 1 tỷ, 10 tỷ và 100 tỷ đồng |
| Trượt giá | 0, 1 và 2 bước giá mỗi chiều |
| Phí và thuế | Như lượt đánh giá gốc: 15 bps mỗi chiều và 10 bps thuế bán |

- **Ô chính để đọc:** vốn 1 tỷ đồng, trượt 1 bước giá. Các ô còn lại cho biết kết quả nhạy thế nào.
- **Nguồn của quy tắc sàn:** lô, biên độ và bước giá là quy định giao dịch cổ phiếu trên HOSE; cả 13
  mã đều niêm yết ở HOSE. Tài liệu này chưa dẫn số hiệu văn bản; khi viết khóa luận cần dẫn văn bản
  gốc.

## Hai phép kiểm

1. **Tái lập số đã niêm phong.** Khi tắt mọi quy tắc trên, mô-đun phải cho đúng lợi suất sau phí của
   từng nhánh trong lượt đánh giá đã niêm phong, sai không quá 1e-9. Nếu không, nó không ghi kết quả.
2. **Quy tắc sàn có khớp dữ liệu không.** Với bộ giá đã niêm phong, 9.983 trong 9.983 phiên của 13
   mã có giá cao nhất và thấp nhất nằm trong biên độ tính theo quy tắc trên, và 9.978 phiên có đủ bốn
   giá đúng bước giá. Phép kiểm này chỉ đọc giá, không đọc câu trả lời của model, và được chạy trước
   khi commit quy tắc.

## Không mô phỏng

- Hàng đợi trong phiên và việc lệnh ở phiên khớp lệnh định kỳ có khớp hay không.
- Tác động giá của lệnh lớn ngoài mức trần khối lượng 10%. Khối lượng khớp ở phiên mở cửa nhỏ hơn cả
  ngày nhiều, nên mức 10% của cả ngày là giả định dễ dãi.
- Trần khối lượng ở chiều bán, lô lẻ, ký quỹ và lãi tiền gửi.
- Một lệnh bán bị dời vì giá sàn có thể rơi vào ngày giao dịch không hưởng quyền; giá thô khi đó
  làm lợi suất thấp hơn thực tế. Số lệnh bị dời được báo để biết trường hợp này có xảy ra không.

## Kết quả

Chưa tính. Mục này được viết sau khi quy tắc đã commit.

## Chạy lại

```powershell
.\run.ps1 final-portfolio-frictions --evaluation <mã lượt đánh giá đã niêm phong>
```

Kết quả nằm ở `outputs/final-portfolio-frictions/<mã lượt>/analysis.json`, kèm bản sao cấu hình và
mã nguồn đã dùng.
