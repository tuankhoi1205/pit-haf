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

### Kết quả (registry `20261128T033146Z-0de718bd`)

Hai run được ghép theo thứ tự. Run `020244Z` thu được 48/89 nguồn vì timeout 25 giây.
Run bổ sung `032549Z` có giãn cách 5 giây và timeout 90 giây, thu được 63/63 nguồn. Luồng
tin đủ cả 65/65 nhóm mã-năm.

| Chỉ số | Giá trị |
|---|---:|
| Phiên bản có bằng chứng / tổng | 152 / 181 |
| Chỉ có ngày trên trang doanh nghiệp | 103 |
| Chỉ có tin Vietcap | 33 |
| Có cả hai lớp | 16 |
| Cảnh báo file đã thay | 12 |

Ở 16 tài liệu có cả hai lớp, 4 trùng ngày và 13 lệch không quá 1 ngày. Tin Vietcap muộn
hơn ở 12 trường hợp, không lần nào sớm hơn. Lệch lớn nhất là 5 ngày, ở BCTC bán niên 2025
của HPG: tin khớp là bản giải trình nộp sau BCTC, và quy tắc chọn ngày muộn nhất nên mốc
chỉ bị đẩy về sau. Ngày trên trang doanh nghiệp trùng ngày trong tên file ở 48 trường
hợp và lệch 1 ngày ở 6 trường hợp.

29 phiên bản còn bị cách ly:
- 26 BCTC năm và bán niên của TCB không in "phát hành ngày".
- Báo cáo thường niên tiếng Anh 2024 của FPT.
- BCTC quý 4/2024 của FPT.
- BCTC riêng bán niên 2024 của HPG.

Báo cáo thường niên có bằng chứng: ACB 2024; BID 2024; DPM, FPT, GAS, HPG, PNJ, REE, TCB và
VNM 2022–2025; MWG và SSI 2022–2024; VCB 2024.

Áp vào 390 mẫu khung (chỉ dùng ngày khả dụng, không dùng nhãn):

| Tập | Mẫu | Có báo cáo thường niên qua cổng |
|---|---:|---:|
| Phát triển | 156 | 115 |
| Validation | 78 | 60 |
| Test | 156 | 148 |

Các mẫu còn thiếu thuộc ACB, BID và VCB, cộng REE ở tập phát triển (vì file báo cáo
thường niên 2022 đã bị thay). Báo cáo thường niên ngân hàng tải bổ sung (mục dưới) chưa có
trong 181 phiên bản này.

Lịch sử run được giữ đủ:
- `015356Z`: bộ đọc từ chối các tin gắn mã khác.
- `022048Z`: dừng tay sau khi gặp 418.
- `022352Z`, `024213Z`: có giãn cách nhưng bị 418 ngay từ request đầu.

Hai registry thiếu tin là `022612Z` và `024314Z`; chúng được giữ như bản bị thay thế.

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
năm này trên trang IR, và không lấy từ trang bên thứ ba. Mốc khả dụng của 27 phiên bản được gán ở
v1.1 (mục dưới).

## Bằng chứng ngày công bố v1.1

```powershell
.\run.ps1 publication-evidence-v11 --capture
.\run.ps1 publication-evidence-v11 --build <capture-run-id>
.\run.ps1 publication-evidence-v11 --replay outputs/publication-evidence-v11/<run-id>
```

v1.1 là module có phiên bản mới; v1.0 giữ nguyên hash. v1.1 đọc hai run thu v1.0 qua code
v1.0, cùng một run thu mới gồm 4 trang API bài viết của ACB và trang danh sách báo cáo của
BIDV. Danh sách đích lấy từ hai registry đã ghim: v0.5 và corpus bổ sung, tổng 208 phiên bản.

| Lớp bằng chứng mới | Quy tắc |
|---|---|
| Bản ghi CMS của ACB | Bản ghi API của đúng file: `created_at` (UTC, quy về ngày +07:00) là nhân chứng công bố; `updated_at` muộn hơn là cận file đã thay |
| Ngày trên danh sách BIDV | `publishdate` của mục nhúng trong trang báo cáo, gắn vào đúng file hoặc trang chi tiết chứa tài liệu |

Kết quả registry `20261128T040353Z-865e34d4`: **179/208** phiên bản có bằng chứng, gồm cả
27/27 phiên bản bổ sung. 181 dòng v0.5 giống hệt v1.0. Riêng BIDV 2024 có thêm ngày trên
danh sách (18/04/2025), nhưng mốc khả dụng không đổi vì tin Vietcap ra muộn hơn (21/04).
23 file ACB có bản ghi CMS được cập nhật sau khi tạo, nên mốc khả dụng chờ tới ngày cập
nhật:
- Các chương FY2022: từ 13/01/2024.
- Phần lớn các chương FY2023: từ 25/05/2024.
- Bản FY2023 đầy đủ đã ký (scan): từ 29/03/2024.

BIDV FY2022 khả dụng từ 21/04/2023, FY2023 từ 01/05/2024.

| Tập | Mẫu | Có báo cáo thường niên qua cổng (v1.0 → v1.1) |
|---|---:|---:|
| Phát triển | 156 | 115 → 133 |
| Validation | 78 | 60 → 72 |
| Test | 156 | 148 → 153 |

Ở tập test chỉ còn thiếu VCB, ở các tháng trước khi có báo cáo FY2024 (18/04/2025). Ở tập
phát triển còn thiếu ACB (07–12/2023, do chương FY2022 bị cập nhật 12/01/2024), REE và VCB.

## Bằng chứng ngày công bố v1.2 (dùng cho run cuối)

```powershell
.\run.ps1 publication-evidence-v12 --build
.\run.ps1 publication-evidence-v12 --replay outputs/publication-evidence-v12/<run-id>
```

Soát lại 29 phiên bản còn bị cách ly ở v1.1 thì thấy lỗi nằm ở quy tắc v1.0. Quy tắc đó chỉ đọc ngày của Techcombank
khi có cụm "phát hành ngày", trong khi phần lớn mục trong danh sách TCB ghi ngày ở cuối tiêu đề sau dấu gạch
("BCTC 9 tháng năm 2023 – 23/10/2023"). v1.2 thêm quy tắc đọc ngày cuối tiêu đề và dựng lại v1.1 từ
đúng các run thu đã niêm phong, không gửi request nào. Ngày chỉ gắn vào link của chính mục đó. Cửa sổ
1–400 ngày của v1.0 vẫn áp dụng, nên một file bị đặt nhầm vào mục của quý trước sẽ bị loại chứ
không được khả dụng sớm.

Kết quả registry `20261128T064312Z-f4dd0d80`: **205/208** phiên bản có bằng chứng. So với v1.1 chỉ
26 BCTC của TCB thay đổi, ví dụ quý 3/2023 khả dụng từ 24/10/2023 và BCTC năm 2023 đã kiểm toán từ
29/03/2024. Mọi dòng khác giữ nguyên. Ba phiên bản vẫn bị cách ly vì không có nguồn ngày hợp lệ:
- Báo cáo thường niên tiếng Anh 2024 của FPT và BCTC quý 4/2024 tiếng Anh của FPT: luồng tin không
  có tin tiếng Anh, trang IR tiếng Anh của FPT không ghi ngày.
- BCTC riêng bán niên 2024 của HPG: không còn trên danh sách HPG, luồng tin không có tin nêu nó.

Độ phủ báo cáo thường niên theo cổng thời gian không đổi so với v1.1 (phát triển 133/156, validation
72/78, test 153/156). Phần tăng thêm là BCTC quý và bán niên của TCB.

## Giới hạn

- Một vendor giá, không có nguồn sàn độc lập. Giá raw không điều chỉnh, nên cửa sổ có
  GDKHQ bị bỏ thay vì tự điều chỉnh.
- Ngày GDKHQ của Vietcap và chuỗi điều chỉnh của VNDIRECT là khai báo của nhà cung
  cấp, không phải hồ sơ của sàn.
- Luồng Vietcap là bên chuyển tiếp công bố thông tin. Ngày trên trang doanh nghiệp là
  khai báo của chính doanh nghiệp. Việc file bị thay chỉ suy được từ ngày trong đường
  dẫn, nên không loại trừ được khi đường dẫn không mang ngày.
- Tài liệu thiếu bằng chứng (3/208 ở v1.2) bị cách ly chứ không được đoán ngày.
