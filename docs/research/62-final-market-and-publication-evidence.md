# 62 — Dữ liệu thực nghiệm cuối: giá, sự kiện quyền, nhãn và ngày công bố

Ngày 28/11/2026. Đây là các đầu vào [protocol v1.0](61-final-experiment-protocol.md)
yêu cầu trước khi chạy: bảng giá một vendor, lịch phiên, ngày giao dịch không hưởng
quyền, nhãn 5 phiên cho 390 mẫu khung, và ngày công bố có bằng chứng của báo cáo
trong universe. Mọi phản hồi nguồn được lưu nguyên byte trong `outputs/`, niêm phong
bằng hash và dựng lại được. Không gọi model, không tạo nhãn người. Dữ liệu vendor
không được đưa lên GitHub; repo chỉ giữ metadata và hash.

```powershell
.\run.ps1 final-market --capture
.\run.ps1 final-market --build <capture-run-id>
.\run.ps1 final-market --replay outputs/final-market-panels/<run-id>
.\run.ps1 publication-evidence --capture
.\run.ps1 publication-evidence --build <capture-run-id>
.\run.ps1 publication-evidence --replay outputs/publication-evidence/<run-id>
```

Capture gửi đúng một GET cho mỗi nguồn: không cookie, không thông tin đăng nhập,
không tự đi theo redirect, không retry. Lỗi được ghi lại cùng run, không bị bỏ.

## Giá và lịch phiên

- Nguồn: VNDIRECT `stock_prices` cho 13 mã (giá nghìn đồng × 1000 = VND, trường raw)
  và `vnmarket_prices` cho VNINDEX (điểm). Không ghép hay fallback sang nguồn khác.
- Cửa sổ 03/01/2023–30/01/2026: **768 phiên**. Bắt đầu trước 6/2023 để quyết định
  tháng 7/2023 có đủ 60 phiên lịch sử cho đặc trưng giá. Lịch phiên lấy từ VNINDEX;
  cả 13 mã có đủ 768 phiên, không phiên nào nằm ngoài lịch.
- Mỗi dòng phải đúng mã, sàn HOSE, loại STOCK/COMPOSITE, ngày trong cửa sổ, không
  trùng phiên và đủ trang. Một bar bị cách ly: VNM 13/05/2025 có giá đóng cửa nằm ngoài
  biên cao/thấp, nhiều khả năng vendor đã ghi giá điều chỉnh của ngày trước GDKHQ.

## Ngày giao dịch không hưởng quyền

Ngày GDKHQ là hợp của ba nhân chứng. Một nguồn bỏ sót sự kiện thì cửa sổ nhãn vẫn bị
chặn:

| Nhân chứng | Nguồn |
|---|---|
| Ngày GDKHQ của sự kiện DIV/ISS | Vietcap IQ events |
| Giá tham chiếu khác giá đóng cửa phiên trước | Trường `basicPrice` của VNDIRECT |
| Hệ số giá điều chỉnh/giá raw đổi quá 0,1% | Trường `ad*` của VNDIRECT |

Kết quả: 73 ngày. 56 ngày cả ba nguồn đều ghi nhận. 15 ngày chỉ Vietcap ghi nhận, đều
là ESOP hoặc phát hành riêng lẻ, nên không điều chỉnh giá tham chiếu. 2 ngày chia cổ
tức tiền mặt (REE 12/04/2024, VNM 14/05/2025) có hệ số đổi nhưng giá tham chiếu bằng
giá đóng cửa trước. Quy tắc hợp đã đăng ký trong cấu hình trước khi xem dữ liệu, nên
các ngày ESOP vẫn chặn cửa sổ nhãn. Đây là lựa chọn bảo thủ: mất 4 mẫu.

## Nhãn 5 phiên

| Tập | Có nhãn | Có GDKHQ trong cửa sổ |
|---|---:|---:|
| Phát triển (7/2023–6/2024) | 154 | 2 |
| Validation (7–12/2024) | 76 | 2 |
| Test (2025) | 149 | 7 |
| Tổng | 379 | 11 |

Không mẫu nào bị purge hay thiếu cửa sổ. Phiên quyết định có bar ở mọi mẫu. Tỷ lệ UP
là 102/154 ở tập phát triển và chỉ 17/76 ở validation. Mọi mã trong cùng tháng dùng
chung một cửa sổ đầu tháng sau, nên validation thực chất chỉ có 6 khối tháng tương
quan mạnh. Ngưỡng abstention chọn trên validation vì vậy rất nhiễu, và điều này cần
ghi vào giới hạn. Tóm tắt cố ý không đếm hướng nhãn của tập test; chỉ evaluator đã
khóa mới đọc nhãn test.

## Ngày công bố

Mục tiêu là mỗi phiên bản báo cáo trong corpus có một mốc `available_at` chứng minh
được, hoặc bị cách ly. Danh sách đích lấy tất định từ registry corpus v0.5 đã ghim
hash: báo cáo thường niên và BCTC của 13 mã, kỳ 2022–2025, gồm **181 phiên bản**.

| Lớp bằng chứng | Nguồn và quy tắc |
|---|---|
| Luồng công bố thông tin của công ty chứng khoán | Tin Vietcap IQ có tiêu đề dạng `MÃ: …` nêu đúng loại báo cáo, năm, kỳ và phạm vi (hợp nhất/riêng); loại tin nghị quyết, biên bản, tài liệu họp, gia hạn, đính chính, bổ sung; lấy tin sớm nhất khớp |
| Ngày ghi trên trang danh sách của doanh nghiệp | Ngày in cạnh **đúng liên kết** tài liệu: ô `time` của HPG, ngày trong ngoặc của PNJ, "phát hành ngày" trong JSON của TCB |

- Ngày của một nhân chứng chỉ được nhận nếu rơi trong 1–400 ngày sau kỳ báo cáo; ngày
  bị loại được giữ kèm lý do.
- Ngày công bố là ngày **muộn nhất** trong các nhân chứng được nhận, nên bất đồng chỉ
  làm mốc khả dụng muộn đi. `available_at` là 00:00 +07:00 ngày kế tiếp.
- **Cảnh báo file đã thay:** nếu đường dẫn hoặc tên file mang ngày muộn hơn ngày công
  bố (`/2025/03/` hoặc tiền tố `20250318-`), bản byte đang giữ có thể là bản tải lại.
  Khi đó mốc khả dụng lùi tới ngày đó; với thư mục chỉ có tháng thì lùi tới cuối
  tháng. Ví dụ, báo cáo thường niên 2023 của HPG ghi ngày 10/04/2024 nhưng file nằm ở
  thư mục 2025/03. Báo cáo thường niên 2022 của REE là bản "update-14-04-2023" đặt ở
  thư mục 2023/11.
- Không có nhân chứng nào thì tài liệu vẫn bị cách ly, đúng protocol.

Protocol v1.0 nêu "trang doanh nghiệp hoặc sàn". Luồng Vietcap chuyển tiếp công bố
thông tin của sàn nhưng không phải hồ sơ của sàn, nên được báo cáo như một lớp bằng
chứng riêng. Hai lớp không được gộp ngầm.

Internet Archive không dùng được vì lỗi chứng chỉ SSL trên mạng của máy chạy;
không tắt kiểm tra chứng chỉ để vượt lỗi. Trang PV GAS trả 403. API tin của Vietcap rất
chậm và có lúc trả 418. Mỗi lần thu không retry: nhóm mã-năm thiếu được bổ sung bằng
một run thu mới có ghi lại. Bước build ghép các run theo thứ tự; mỗi nhóm lấy từ run
đầu tiên có đủ trang, nếu không có thì lấy phần dài nhất, và lưu nguồn gốc từng nhóm.
Run thu bổ sung giãn cách 5 giây giữa các request và dừng ngay khi gặp 418/429.

Một nhóm tin thiếu trang không gây rò rỉ: trang bị thiếu chỉ có thể làm ngày từ luồng
tin muộn đi hoặc mất hẳn, không làm tài liệu khả dụng sớm hơn. Mỗi dòng ghi
`news_feed_complete` để báo năm tin liên quan đã đủ hay chưa.

### Kết quả hiện tại (registry `20261128T024314Z-bdc5ba87`)

| Chỉ số | Giá trị |
|---|---:|
| Phiên bản có bằng chứng / tổng | 133 / 181 |
| Chỉ có ngày trên trang doanh nghiệp | 115 |
| Chỉ có tin Vietcap | 14 |
| Có cả hai lớp (Vietcap muộn hơn 1 ngày ở cả 4) | 4 |
| Cảnh báo file đã thay | 10 |
| Nhóm mã-năm tin: đủ / thiếu trang / chưa có | 24 / 7 / 34 |

Kiểm tra chéo với ngày trong tên file: ngày trên trang doanh nghiệp trùng tên file ở 48
trường hợp, lệch đúng 1 ngày ở 6 trường hợp. BCTC quý của HPG, PNJ và TCB có nhiều
bằng chứng nhất. BCTC năm và bán niên của TCB không ghi "phát hành ngày" nên còn bị
cách ly. Đã có bằng chứng cho báo cáo thường niên của BID 2024, DPM 2023, GAS 2023–2025,
HPG 2022–2025, MWG 2024, PNJ 2022–2025, REE 2022–2023, SSI 2022 và 2024, TCB 2023, VCB
2024, VNM 2023–2024. ACB và FPT chưa có báo cáo thường niên nào được chứng minh, vì
các năm tin tương ứng chưa thu được.

Áp vào 390 mẫu khung (chỉ dùng ngày khả dụng, không dùng nhãn):

| Tập | Mẫu | Có ít nhất một báo cáo qua cổng | Có báo cáo thường niên qua cổng |
|---|---:|---:|---:|
| Phát triển | 156 | 66 | 57 |
| Validation | 78 | 48 | 48 |
| Test | 156 | 123 | 123 |

Ở tập test, các mẫu còn thiếu báo cáo thường niên thuộc ACB, BID, FPT, MWG và VCB.
Registry này an toàn để dùng nhưng chưa đủ. Cần một lần thu bổ sung khi Vietcap mở
lại. Các báo cáo thường niên ngân hàng tải bổ sung (mục dưới) chưa có trong 181 phiên bản
này.

Lịch sử run được giữ đủ:
- `015356Z`: bộ đọc từ chối các tin gắn mã khác.
- `020244Z`: 48/89 nguồn, timeout ở mức 25 giây.
- `022048Z`: dừng tay sau khi gặp 418.
- `022352Z`, `024213Z`: có giãn cách nhưng bị 418 ngay từ request đầu.

Registry `022612Z` dựng trước khi code capture hash chính nó từ đầu run; nó có cùng
các dòng bằng chứng và được giữ như bản bị thay thế.

## Bổ sung báo cáo thường niên ngân hàng

Corpus v0.5 thiếu báo cáo thường niên FY2022–FY2023 của ACB, BIDV và Vietcombank. Ngày
28/11/2026 bổ sung được từ trang của chính doanh nghiệp bằng công cụ thu sẵn có của
corpus: đọc robots.txt, chỉ tải từ host trong allowlist, ghi cả lỗi, lưu blob theo hash. Có
27 phiên bản, 891 trang, 776 trang có lớp chữ. Metadata nằm ở
`data/corpus/final-supplement-v1.0/`, cùng schema với registry v0.5; file PDF không được đưa
lên repo.

| Doanh nghiệp | FY | Phiên bản |
|---|---|---|
| ACB | 2022 | 12 file theo chương (gồm BCTC hợp nhất và riêng) |
| ACB | 2023 | 1 bản đầy đủ đã ký (scan, không có lớp chữ) và 12 file theo chương |
| BIDV | 2022, 2023 | Mỗi năm 1 bản đầy đủ |

API của ACB trả về `created_at` và `updated_at` cho từng file. Các chương FY2022 được tạo
ngày 20/04/2023 nhưng cập nhật ngày 12/01/2024. Bản FY2023 đã ký được tạo và chưa sửa từ
27/03/2024. Các chương FY2023 được cập nhật từ 04/04/2024 tới 26/02/2025. Theo quy tắc cảnh
báo file đã thay, mốc khả dụng phải chờ tới ngày cập nhật. Vietcombank không còn đăng hai
năm này trên trang IR, và không lấy từ trang bên thứ ba. Mốc khả dụng của 27 phiên bản sẽ
được gán ở lần dựng bằng chứng ngày công bố tiếp theo. Lần đó cần quy tắc cho ngày CMS của
ACB và trang danh sách của BIDV, nên phải là module có phiên bản mới, không sửa module
v1.0 đã ghim.

## Giới hạn

- Một vendor giá, không có nguồn sàn độc lập. Giá raw không điều chỉnh, nên cửa sổ có
  GDKHQ bị bỏ thay vì tự điều chỉnh.
- Ngày GDKHQ của Vietcap và chuỗi điều chỉnh của VNDIRECT là khai báo của nhà cung
  cấp, không phải hồ sơ của sàn.
- Luồng Vietcap là bên chuyển tiếp công bố thông tin. Ngày trên trang doanh nghiệp là
  khai báo của chính doanh nghiệp. Việc file bị thay chỉ suy được từ ngày trong đường
  dẫn, nên không loại trừ được khi đường dẫn không mang ngày.
- Độ phủ ngày công bố còn thiếu (34 nhóm tin chưa có). Tài liệu thiếu bằng chứng bị cách
  ly chứ không được đoán ngày.
