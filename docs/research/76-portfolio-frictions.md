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
- **Nguồn của quy tắc sàn:** Quy chế Niêm yết và giao dịch chứng khoán niêm yết, ban hành kèm Quyết
  định 17/QĐ-HĐTV ngày 31/3/2022 của Sở Giao dịch Chứng khoán Việt Nam. Điều 31 quy định làm tròn xuống
  giá trần và làm tròn lên giá sàn theo đơn vị yết giá. Phụ lục III mục 1 quy định cho HOSE: lô chẵn 100
  cổ phiếu, đơn vị yết giá 10, 50 và 100 đồng theo ba khoảng giá, biên độ ±7% so với giá tham chiếu.
  Cả 13 mã đều niêm yết ở HOSE. Văn bản được đọc ngày 24/12/2026 trên luatvietnam.vn; tài liệu này
  chưa kiểm tra các lần sửa đổi sau đó, nên dựa thêm vào phép kiểm với dữ liệu ở mục dưới.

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

Ngày 24/12/2026, sau khi quy tắc được commit (`3914e8b`). Lượt phân tích của bản chính là
`20261224T121901Z-2ba38648` (SHA-256 kết quả `041fe6e5…37e3e5`), của bản Instruct là
`20261224T121808Z-7ad1898d` (`781c8670…4f96aa`). Cả hai tái lập đúng lợi suất đã niêm phong của mọi
nhánh khi tắt các quy tắc.

### Tập test 2025, vốn 1 tỷ đồng (lợi suất cả giai đoạn)

| Nhánh | Đã đăng ký (chỉ phí) | Trượt 0 | Trượt 1 bước giá (ô chính) | Trượt 2 bước giá |
|---|---:|---:|---:|---:|
| Q3 đà giá 20 phiên | +3,1% | +2,2% | +0,6% | −1,2% |
| Q4 logistic giá | −5,1% | −6,2% | −8,8% | −11,0% |
| L1 RAG có cổng | −6,8% | −8,8% | −11,0% | −13,5% |
| D2 RAG không cổng (chẩn đoán) | −5,0% | −7,1% | −9,9% | −12,9% |
| L2 một agent | −6,0% | −7,6% | −10,5% | −13,4% |
| HAF phân cấp | −3,3% | −4,1% | −6,2% | −8,6% |
| A5 HAF không verifier | −3,2% | −4,1% | −6,2% | −8,6% |
| A7 HAF không công cụ báo cáo | −1,2% | −2,0% | −4,2% | −6,3% |
| Bản Instruct: L1 | −6,8% | −8,9% | −11,4% | −14,3% |
| Bản Instruct: L2 | −0,1% | −0,8% | −3,2% | −6,0% |
| Bản Instruct: HAF | −4,1% | −5,4% | −7,5% | −9,6% |

- **Mốc so sánh giữ nguyên như đã đăng ký:** VNINDEX +48,4%, mua và giữ đều 13 mã +21,1% cùng giai
  đoạn. Hai mốc này không chạy lại với các quy tắc trên.
- **Không nhánh LLM nào có lãi ở ô chính.** Khoản lỗ của HAF gần gấp đôi, từ 3,3% lên 6,2%. Lãi nhỏ
  của Q3 gần như mất hết (+0,6%).
- **Thứ tự giữa các nhánh hầu như không đổi,** nên phần này không đổi nhận định nào của tài liệu 64.

### Từng quy tắc góp bao nhiêu

- **Trượt giá là phần lớn nhất.** Mỗi bước giá mỗi chiều làm HAF mất thêm khoảng 2 điểm phần trăm
  trên khoảng 100 lần mua bán.
- **Giá sàn có xảy ra thật.** Ở tập test, 7 lệnh bán của HAF (12 của L2) không bán được ở giá đóng
  cửa phiên s4. Cả 7 lệnh nằm trong một cửa sổ, kết thúc ngày 08/04/2025, khi thị trường giảm sàn
  hàng loạt. Sáu lệnh bán được ở phiên sau với giá thấp hơn hoặc gần bằng, một lệnh (PNJ) phải chờ
  hai phiên. Không cửa sổ nào trong số này chứa ngày giao dịch không hưởng quyền.
- **Giá trần không chặn lệnh mua nào,** ở cả hai tập và mọi nhánh.
- **Trên validation** không có lệnh nào gặp trần hay sàn; mọi nhánh vẫn lỗ và lỗ thêm khoảng 1 điểm
  phần trăm ở ô chính.
- **Phép tính thêm sau khi thấy kết quả** (HAF bản chính, test, vốn 1 tỷ; không nằm trong quy tắc đặt
  trước): chỉ thêm lô thì −3,0%; thêm biên độ thì −4,1%; thêm một bước giá trượt thì −6,2%.

### Theo mức vốn (HAF bản chính, test, trượt 1 bước giá)

| Vốn | Lợi suất | Số lần mua | Suất không đủ một lô | Lệnh bị cắt vì khối lượng | Lệnh mua lớn nhất so với khối lượng phiên |
|---|---:|---:|---:|---:|---:|
| 100 triệu đồng | −0,8% | 83 | 18 | 0 | 0,05% |
| 1 tỷ đồng | −6,2% | 101 | 0 | 0 | 0,6% |
| 10 tỷ đồng | −6,6% | 101 | 0 | 0 | 6,2% |
| 100 tỷ đồng | −3,8% | 101 | 0 | 22 | 10% (mức trần) |

- **Vốn 100 triệu và 100 tỷ lỗ ít hơn chỉ vì mua được ít hơn,** không phải vì chiến lược tốt hơn.
  Với 100 triệu, một suất khoảng 7,7 triệu đồng không đủ mua một lô của mã giá trên 77.000 đồng, nên
  18 trong 101 tín hiệu UP bị bỏ. Với 100 tỷ, 22 lệnh bị cắt ở mức 10% khối lượng của phiên.
- **Tới 10 tỷ đồng, khối lượng chưa phải ràng buộc** theo mức trần 10% của cả ngày; như đã nêu, mức
  này dễ dãi vì lệnh thật vào ở phiên mở cửa.

### Đọc kết quả thế nào

- Mô phỏng đã đăng ký đánh giá các nhánh **nhẹ tay hơn thực tế**: thêm lô, biên độ và một bước giá
  trượt thì mọi nhánh LLM lỗ thêm 3–5 điểm phần trăm trong năm test.
- Kết luận của khóa luận không đổi: chưa nhánh nào cho thấy tín hiệu giao dịch dùng được, và mọi
  nhánh kém xa việc mua và giữ.
- Đây là mô phỏng trên giá đã lưu, không phải giao dịch thật, và vẫn bỏ qua hàng đợi lệnh trong phiên.

## Chạy lại

```powershell
.\run.ps1 final-portfolio-frictions --evaluation <mã lượt đánh giá đã niêm phong>
```

Kết quả nằm ở `outputs/final-portfolio-frictions/<mã lượt>/analysis.json`, kèm bản sao cấu hình và
mã nguồn đã dùng.
