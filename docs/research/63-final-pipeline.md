# 63 — Pipeline thực nghiệm cuối v1.0: cổng thời gian, truy xuất và các nhánh

Ngày 28/11/2026. Pipeline này chạy các nhánh của [protocol v1.0](61-final-experiment-protocol.md)
trên dữ liệu của [tài liệu 62](62-final-market-and-publication-evidence.md). Cấu hình
`configs/final_pipeline_v1_0.json` ghim hash của protocol, panel giá, registry ngày công bố
v1.2, công cụ dòng BCTC và hai catalog. Bộ prompt nằm ở `src/pit_haf/research/final_prompts.py`
(`final_prompts_v1.4`, đã chốt trước validation); hash của nó được ghi vào mọi run. Trên tập
phát triển, bộ prompt được sửa tại chỗ, nên mỗi run chỉ replay được ở commit chứa bộ prompt của
nó (xem data card).

```powershell
.\run.ps1 final-statement-tool --build
.\run.ps1 final-pipeline --split development --months 2023-07
.\run.ps1 final-pipeline --replay outputs/final-runs/<run-id>
```

## Cổng thời gian và bằng chứng

| Nguồn | Khi nào được đọc |
|---|---|
| Báo cáo thường niên, BCTC | Chỉ khi registry v1.2 có `available_at` ≤ `decision_at`, kỳ báo cáo không cũ quá 2 năm |
| Tin tức (`news_article`, `issuer_news`) | Từ 00:00 +07:00 ngày kế tiếp sau ngày đăng của nhà cung cấp, trong 120 ngày gần nhất |
| Dòng BCTC | Dòng đã giải của báo cáo năm mới nhất qua cổng có khối BCTC hợp nhất |
| Giá | Bar tới giá đóng cửa phiên quyết định; tỷ số giá trong cửa sổ dùng giá điều chỉnh của vendor |

Truy xuất là BM25 trên đúng tập đã qua cổng, nên văn bản tương lai không lọt vào thống kê
xếp hạng. Mỗi đoạn văn giữ phiên bản, trang và offset để trích dẫn. Nhánh D2 dùng cùng nguồn
của mã đó nhưng không có điều kiện thời gian. Nó chỉ dùng để đo tỷ lệ đoạn văn mà model nhìn
thấy từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày, không phải một dự báo hợp lệ.

## Công cụ dòng BCTC

`final-statement-tool` chạy bộ giải v0.2 đã đóng băng (parser v0.13, bộ định vị v0.2, kiểm
đẳng thức v0.2) trên 75 báo cáo năm có lớp chữ của universe. Kết quả: 21 tài liệu tìm được khối
BCTC hợp nhất hoàn chỉnh, không đẳng thức nào sai, 54 tài liệu không có khối hoàn chỉnh (cả 24
file theo chương của ACB). Khi không có khối, công cụ trả "không có dòng", không đoán số. Độ
phủ thấp này là giới hạn đã biết của bộ giải v0.2.

## Các nhánh

| Nhánh | Bằng chứng | Lượt gọi tối đa |
|---|---|---:|
| Q3 | Lợi suất 20 phiên > 0 thì UP | 0 |
| L0 | Không có bằng chứng | 1 |
| L1 | 5 đoạn văn qua cổng (báo cáo + tin) | 1 |
| D2 | 5 đoạn văn không qua cổng (chẩn đoán) | 1 |
| L2 | Đoạn báo cáo, tin, dòng BCTC, tóm tắt giá → phân tích → quyết định | 2 |
| HAF | Chuyên gia cơ bản (báo cáo + dòng BCTC), tin tức, kỹ thuật → verifier → rủi ro → tổng hợp | 6 |
| A5 | HAF bỏ verifier | 5 |
| A7 | HAF bỏ dòng BCTC ở chuyên gia cơ bản | 6 |

Model là Qwen3:4b qua Ollama với digest đã ghim; digest khác thì run dừng. Cấu hình: ngữ cảnh
4.096, tối đa 512 token đầu ra, temperature 0, seed 42, không thinking, không retry. Đầu ra là JSON
theo lược đồ cố định. Một request trùng hệt request trước trong cùng run sẽ dùng lại phản hồi
đã lưu, và việc dùng lại được ghi cho từng nhánh. Nhờ vậy A5 và A7 không gọi lại các chuyên gia
giống HAF. Verifier của HAF chỉ cho các nhận định được đánh giá `supported` đi tiếp; nhận định
không có đánh giá bị loại.

Mọi nhận định được kiểm bằng quy tắc: ID trích phải nằm trong bằng chứng đã đưa cho model, và
mọi số có từ 3 chữ số trở lên phải có mặt trong bằng chứng được trích. Runner chỉ lọc mẫu có
nhãn hợp lệ (cửa sổ đủ, không có GDKHQ) và không bao giờ đọc giá trị nhãn. Tập test bị từ chối
nếu chưa có `configs/final_test_lock.json` ghi đúng hash cấu hình và bộ prompt. Replay dựng lại
từng mẫu từ dữ liệu đã niêm phong và phản hồi đã lưu, không gọi model.

## Chạy thử trên tập phát triển

Lần chạy thử đầu dùng bộ prompt v1.0 trên 3 mẫu tháng 7/2023 (run `20261128T103057Z-07c56ed2`, 38
lượt gọi, khoảng 12,7 lượt mỗi mẫu). Kết quả cho thấy:
- Cổng thời gian hoạt động: L1 không thấy đoạn văn nào từ tài liệu tương lai, còn D2 thấy 4–5/5
  đoạn từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày.
- Không có trích dẫn sai ID.
- A5 và A7 dùng lại đúng các lượt gọi trùng của HAF.

Có hai vấn đề:
- Một lượt tổng hợp của A5 dừng vì sinh vượt 512 token. Lược đồ v1.0 cho phép đầu ra dài hơn
  ngân sách token, và vì không retry nên lượt đó bị tính là ABSTAIN do lỗi model.
- Có quyết định trả DOWN nhưng vẫn ghi `abstain_reason`.

Bộ prompt v1.1 (chỉ sửa trên tập phát triển, trước mọi run validation hay test) thu gọn đầu ra:
tối đa 3 nhận định, mỗi nhận định ≤ 200 ký tự, phần tóm tắt ≤ 300 ký tự. Prompt cũng ghi rõ
`abstain_reason` là "none" khi không ABSTAIN. Runner gắn cờ `inconsistent_abstain_reason` khi
model vẫn trả như vậy. Run v1.0 được giữ làm lịch sử. Nó chỉ replay được bằng bản code đã chép
trong chính run đó.

Một run v1.1 trên cả tháng 7/2023 bị ngắt khi phiên làm việc kết thúc, lúc mới xong 5/13 mẫu
(`20261128T104815Z-f1e3833b`). Run này được niêm phong kèm `INTERRUPTED.json` và không dùng cho
kết quả nào. Trong đó có 2/71 lượt verifier bị cắt vì vượt 512 token, do ghi chú cho 7–9 nhận định
quá dài. Bộ prompt v1.2 (chỉ sửa trên tập phát triển) cho verifier xét tối đa 9 nhận định, mỗi ghi
chú ≤ 60 ký tự.

### Tháng 7/2023 với prompt v1.2 (chẩn đoán phát triển, chưa phải kết quả)

Run `20261129T024749Z-36201670` có 12 mẫu (mẫu VNM không có nhãn vì có ngày GDKHQ trong cửa sổ),
đủ 8 nhánh. Có 156 lượt gọi model, cả 156 đều trả JSON đúng lược đồ; trung vị 15 giây mỗi lượt,
khoảng 15 token/giây. Một lượt kéo dài khoảng 14 giờ vì máy ngủ giữa chừng (chế độ giữ máy thức
chỉ chặn ngủ khi rảnh). Lượt đó vẫn trả kết quả hợp lệ, nhưng phải loại khỏi chỉ số độ trễ.

| Nhánh | Coverage | Macro-F1 | Accuracy | Trích dẫn hợp lệ | Nhận định có số không khớp |
|---|---:|---:|---:|---:|---:|
| Q3 | 1,00 | 0,14 | 0,17 | – | – |
| L0 | 0,00 | – | – | – | – |
| L1 | 0,83 | 0,44 | 0,80 | 1,00 | 0,10 |
| D2 (không cổng) | 1,00 | 0,43 | 0,75 | 1,00 | 0,07 |
| L2 | 0,92 | 0,45 | 0,82 | 1,00 | 0,09 |
| HAF | 1,00 | 0,45 | 0,83 | 1,00 | 0,04 |
| A5 | 1,00 | 0,45 | 0,83 | 1,00 | 0,06 |
| A7 | 1,00 | 0,45 | 0,83 | 0,90 | 0,10 |

Trong 12 mẫu có 10 nhãn DOWN. Các nhánh LLM có truy xuất gần như chỉ trả DOWN, nên accuracy cao
nhưng Macro-F1 chỉ khoảng 0,45. Q3 toàn trả UP. Confidence gần như luôn là 0,75, nên ngưỡng
abstention theo confidence có thể ít tác dụng. Đó là những điều cần theo dõi trên cả tập phát
triển, không phải căn cứ để chỉnh prompt theo nhãn. Q4 được fit trên toàn tập phát triển, nên số
trên tháng này là số trong mẫu.

RQ1 trên tháng này: D2 thấy 78% đoạn văn từ tài liệu chưa khả dụng hoặc chưa chứng minh được
ngày, L1 thấy 0%. Một khối tháng không cho khoảng tin cậy có nghĩa, nên con số này chỉ là chẩn
đoán.

### Toàn tập phát triển với prompt v1.2 (chẩn đoán, chưa phải kết quả)

**Các run:** 11 tháng còn lại (8/2023–6/2024) chạy ngày 30/11/2026, mỗi tháng một run, và mỗi run
được replay ngay sau khi xong.
- **Phủ mẫu:** cùng run tháng 7/2023 là 12 run, phủ đủ 154 mẫu phát triển có nhãn; 102/154 nhãn
  là UP.
- **Đồng nhất:** cả 12 run dùng cùng cấu hình, bộ prompt và hash code.
- **Lượt gọi:** 2.015 lượt gọi model khác nhau, khoảng 47 phút mỗi tháng. Chỉ một lượt hỏng: một
  lượt rủi ro ở ACB 31/01/2024 vượt 512 token. HAF, A5 và A7 dùng chung lượt đó, nên cả ba trả
  ABSTAIN ở mẫu này.
- **Đánh giá:** `outputs/final-evaluations-v11/20261130T104110Z-71269fd2`, cấu hình đánh giá v1.2.

| Nhánh | UP / DOWN / ABSTAIN | Coverage | Macro-F1 | Balanced acc. | MCC | Trích dẫn hợp lệ | Có số không khớp |
|---|---|---:|---:|---:|---:|---:|---:|
| Q3 | 86 / 68 / 0 | 1,00 | 0,43 | 0,43 | −0,14 | – | – |
| Q4 (fit trên chính tập này) | – | 1,00 | 0,64 | 0,65 | 0,29 | – | – |
| L0 | 0 / 0 / 154 | 0,00 | – | – | – | – | – |
| L1 | 30 / 88 / 36 | 0,77 | 0,43 | 0,51 | 0,02 | 0,95 | 0,06 |
| D2 (không cổng) | 12 / 140 / 2 | 0,99 | 0,34 | 0,52 | 0,06 | 0,99 | 0,10 |
| L2 | 39 / 109 / 6 | 0,96 | 0,42 | 0,50 | 0,01 | 0,99 | 0,15 |
| HAF | 2 / 151 / 1 | 0,99 | 0,28 | 0,51 | 0,08 | 1,00 | 0,13 |
| A5 | 5 / 146 / 3 | 0,98 | 0,31 | 0,53 | 0,13 | 1,00 | 0,12 |
| A7 | 1 / 147 / 6 | 0,96 | 0,27 | 0,51 | 0,06 | 0,95 | 0,17 |

**Hướng trả lời:** các nhánh phân cấp gần như chỉ trả DOWN, dù 2/3 nhãn là UP. Nguyên nhân nằm
từ tầng chuyên gia, và thấy được mà không cần nhãn.
- **Lập trường chuyên gia:** trên 154 mẫu, không chuyên gia nào có lập trường `positive`.
  - Cơ bản: 115 negative, 39 insufficient.
  - Tin tức: 131 negative, 23 insufficient.
  - Kỹ thuật: 124 negative, 30 neutral. Trong khi đó, lợi suất 20 phiên dương ở 86/154 mẫu.
- **Confidence:** gần như chỉ nhận 0,75 hoặc 0,85, nên Brier của HAF là 0,40 và ECE là 0,41.

**Chẩn đoán endpoint**, bootstrap theo 12 khối tháng:
- **RQ1:** D2 thấy 69% đoạn văn từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày, L1 thấy
  0%. Hiệu là 0,69, khoảng tin cậy [0,62; 0,75].
- **RQ2:** HAF trừ L2 bằng −0,14, khoảng [−0,19; −0,08]. HAF kém hơn vì gần như luôn trả DOWN.
- **D2 trừ L1 (Macro-F1):** −0,08, khoảng [−0,14; −0,01]. Trên tập này, bỏ cổng không làm chỉ số
  đẹp lên.

**Danh mục**, sau phí, từ phiên s0 đầu tiên tới phiên s4 cuối của tập:

| Nhánh | Số lệnh | Lợi suất |
|---|---:|---:|
| L2 | 39 | +4,7% |
| L1 | 30 | +3,0% |
| HAF | 2 | +0,5% |
| Q3 | 86 | +6,3% |
| Q4 (trong mẫu) | 87 | +12,3% |
| Q0 | giữ suốt kỳ | +17,3% (drawdown 17,8%) |
| VNINDEX | – | +4,3% |

**Chi phí:** HAF dùng 5,5 lượt gọi mỗi mẫu, trung vị 83 giây mỗi mẫu (p95 145 giây). L2 mất 40
giây, L1 mất 19 giây.

Đây là số trên tập phát triển, nơi protocol cho phép phát triển prompt. Chủ dự án chọn giữ prompt
v1.2 cho trọn tập phát triển làm mốc, rồi làm bộ prompt v1.3 trước khi chạy validation. Các run
v1.2 replay ở commit `4dd2e15`.

### Bộ prompt v1.3 (chỉ sửa trên tập phát triển)

Có hai nguyên nhân của độ lệch DOWN, và cả hai đều thấy được mà không cần nhãn.
- **Thứ tự sinh:** ngữ pháp JSON của runtime sinh các trường bắt buộc trước, theo thứ tự lược
  đồ. Ở v1.2, `stance`, `direction`, `verdict` và `level` đều là bắt buộc, còn `claims` thì
  không. Vì vậy model chốt lập trường hay hướng ở token đầu tiên, trước khi viết nhận định nào.
  Ví dụ, ở mẫu ACB tháng 8/2023, chuyên gia tin tức ghi `negative` rồi mới viết rằng lợi nhuận
  tăng 25%.
- **Cách đặt nhiệm vụ:** câu "DOWN nếu không dương" nằm trong phần nhiệm vụ chung mà mọi vai trò
  đều đọc, còn chuyên gia không có định nghĩa cho lập trường của mình.

v1.3 sửa đúng hai chỗ đó:
- Mọi trường đều bắt buộc. Trường lý giải (`claims`, `summary`, `note`, `risks`) đứng trước trường
  kết luận, và lược đồ được đưa vào hash của bộ prompt.
- Phần nhiệm vụ chung chỉ định nghĩa mục tiêu.
- Prompt quyết định nói UP và DOWN ngang nhau, nêu khi nào ABSTAIN, và định nghĩa confidence là
  xác suất hướng đã chọn đúng, từ 0,5 tới 1.
- Prompt chuyên gia định nghĩa bốn lập trường.

**Chạy thử** trên 3 tháng phát triển (9/2023, 1/2024, 5/2024; 39 mẫu, 22 nhãn UP), các nhánh Q3,
L0, L1, D2, L2 và HAF. Ba run được replay ngay sau khi xong, mỗi tháng khoảng 51 phút. So với
run v1.2 trên đúng các mẫu đó:

| Nhánh | v1.2: UP / DOWN / ABSTAIN | v1.2: Macro-F1 | v1.3: UP / DOWN / ABSTAIN | v1.3: Macro-F1 |
|---|---|---:|---|---:|
| Q3 | 19 / 20 / 0 | 0,56 | 19 / 20 / 0 | 0,56 |
| L1 | 8 / 22 / 9 | 0,47 | 30 / 5 / 4 | 0,51 |
| D2 (không cổng) | 3 / 35 / 1 | 0,45 | 35 / 2 / 2 | 0,40 |
| L2 | 12 / 25 / 2 | 0,54 | 33 / 3 / 3 | 0,48 |
| HAF | 1 / 37 / 1 | 0,36 | 32 / 4 / 3 | 0,38 |

L0 vẫn ABSTAIN ở mọi mẫu. HAF trừ L2 trên mẫu cả hai cùng trả lời: −0,16 ở v1.2, −0,08 ở v1.3.

- **Phần đã sửa được:** model viết lý giải trước kết luận. Lập trường kỹ thuật bám theo giá: khi
  lợi suất 20 phiên dương thì 12 positive, 7 neutral và không có negative; khi không dương thì
  5 negative, 13 neutral, 2 positive.
- **Phần mới hỏng:** độ lệch đổi chiều sang UP ở mọi nhánh LLM, kể cả L1 và D2 vốn không có
  chuyên gia. Nguyên nhân thấy được mà không cần nhãn:
  - Chuyên gia cơ bản và tin tức không lần nào ghi `negative` (cơ bản 10 positive, 20 neutral;
    tin tức 8 positive, 21 neutral), vì câu "thiếu tin tốt không phải tín hiệu xấu" chỉ nói một
    chiều.
  - HAF chọn UP ở 9/11 mẫu mà không chuyên gia nào nghiêng về bên nào, dù prompt bảo ABSTAIN khi
    bằng chứng không nghiêng về hướng nào.
- **Lượt hỏng:** 4 lượt rủi ro bị cắt vì vượt 512 token (trường `conflicts` không giới hạn độ
  dài), và 3 lượt có prompt cộng đầu ra vượt 4.096 token.

Vì vậy v1.3 không được chốt. Bộ v1.4 sửa ba chỗ này: viết đối xứng câu về lập trường, nói rõ quy
tắc ABSTAIN trong lượt tổng hợp, và giới hạn độ dài `conflicts`.

### Bộ prompt v1.4 (chỉ sửa trên tập phát triển)

v1.4 giữ thứ tự sinh và định nghĩa của v1.3, và đổi ba chỗ:
- Câu về lập trường nói cả hai chiều: thiếu tin tốt không phải tín hiệu xấu, thiếu tin xấu không
  phải tín hiệu tốt. Prompt cũng nêu ví dụ tín hiệu tốt và xấu.
- Prompt quyết định chỉ cho chọn UP hoặc DOWN khi bằng chứng cụ thể nghiêng về hướng đó, và nêu
  các lý do ABSTAIN. Lượt tổng hợp thêm câu: neutral và insufficient không kéo về hướng nào.
- Mỗi mục `conflicts` dài tối đa 100 ký tự.

**Chạy thử** trên đúng 39 mẫu và 6 nhánh của pilot v1.3, ở commit `9dd9c18`. Ba run được replay ngay
sau khi xong, mỗi tháng 51–56 phút.

| Nhánh | v1.3: UP / DOWN / ABSTAIN | v1.3: Macro-F1 | v1.4: UP / DOWN / ABSTAIN | v1.4: Macro-F1 | v1.4: khoảng 95% |
|---|---|---:|---|---:|---|
| Q3 | 19 / 20 / 0 | 0,56 | 19 / 20 / 0 | 0,56 | – |
| L1 | 30 / 5 / 4 | 0,51 | 31 / 6 / 2 | 0,48 | 0,33–0,64 |
| D2 (không cổng) | 35 / 2 / 2 | 0,40 | 34 / 2 / 3 | 0,48 | 0,33–0,64 |
| L2 | 33 / 3 / 3 | 0,48 | 36 / 3 / 0 | 0,39 | 0,29–0,53 |
| HAF | 32 / 4 / 3 | 0,38 | 28 / 9 / 2 | 0,49 | 0,32–0,64 |

Khoảng 95% lấy từ bootstrap theo mẫu (2.000 lần) và chỉ để thấy độ nhiễu. Khoảng tin cậy của
protocol lấy theo khối tháng, mà pilot chỉ có 3 tháng. HAF trừ L2 trên mẫu cả hai cùng trả lời:
−0,16 ở v1.2, −0,08 ở v1.3, +0,09 ở v1.4 (khoảng 95%: −0,06 tới 0,24).

- **Phần đã sửa được:**
  - Cả 413 lượt gọi đều đúng lược đồ, và không lượt nào chạm giới hạn 512 token.
  - Lập trường kỹ thuật vẫn bám theo giá. Khi lợi suất 20 phiên dương: 7 positive, 10 neutral,
    2 negative. Khi không dương: 7 negative, 12 neutral, 1 positive.
  - HAF theo chuyên gia nghiêng rõ: 12/12 UP khi chỉ có một positive, 4/6 DOWN khi chỉ có một
    negative.
- **Phần chưa sửa được:**
  - Chuyên gia cơ bản vẫn không lần nào ghi `negative` (8 positive, 22 neutral, 9 insufficient).
    Chuyên gia tin tức ghi `negative` 1 lần (8 positive, 21 neutral, 9 insufficient).
  - Khi không chuyên gia nào nghiêng, HAF vẫn chọn UP ở 9/13 mẫu, DOWN 3, ABSTAIN 1.
  - L1, D2 và L2 vẫn chọn UP ở 31–36/39 mẫu. Ba nhánh này gọi model một lần và không có lượt tổng
    hợp.
  - 2 lượt có prompt cộng đầu ra vượt 4.096 token.

Mọi chênh lệch Macro-F1 giữa v1.2, v1.3 và v1.4 đều nằm trong khoảng nhiễu của 39 mẫu.

## Chốt bộ prompt v1.4 và runtime

Ngày 07/12/2026, bộ v1.4 được chốt ở commit `f08ce04`, trước run validation đầu tiên. Từ đó
prompt, lược đồ và pipeline không đổi.
- **Hash:** prompt `2be94f8e…`, cấu hình `2386d8ed…`.
- **Phạm vi:** validation và test dùng đúng bộ này.

**Model thật sự là bản Thinking.** Tag `qwen3:4b` trỏ tới Qwen3-4B-Thinking-2507, lượng tử
Q4_K_M, digest `359d7dd4…`. Pipeline gửi `think: false` và đưa lược đồ JSON vào `format`, nên
ngữ pháp buộc model viết JSON ngay từ token đầu. Kiểm trên cả 413 lượt gọi của pilot v1.4:
- không lượt nào có trường `thinking`;
- nội dung đều là JSON thuần;
- mỗi token đầu ra ứng với 2,3–3,5 ký tự, khớp với độ dài JSON.

Như vậy model chạy không suy luận, đúng như protocol ghi. Nhưng đây là chế độ khác với chế độ
model được huấn luyện, và đó là một giới hạn của kết quả.

**Ollama tự cập nhật từ 0.40.19 lên 0.40.21** sau pilot v1.4. Mọi run phát triển và pilot chạy
trên 0.40.19 (ghi ở `model/version.response.raw` của từng run).
- **Gửi lại 3 request pilot đã lưu trên 0.40.21:** cả 3 cho văn bản khác, độ giống 0,88, 0,99
  và 0,91. Hướng dự báo giữ nguyên, một confidence đổi từ 0,8 sang 0,75.
- **Tính tất định:** cùng một request gửi hai lần trên 0.40.21 cho kết quả giống hệt.
- **Hệ quả:** run phát triển chỉ dựng lại được bằng replay từ phản hồi đã lưu, không tái tạo được
  bằng cách gọi lại model.
- **Validation và test phải cùng phiên bản,** vì ngưỡng chọn trên validation được áp cho test.
  Cả 6 run validation ghi 0.40.21. File khóa test chỉ ghim digest model, không ghim phiên bản
  runtime, nên phiên bản phải được kiểm tay trước khi chạy test.

## Tập validation với prompt v1.4

**Các run:** 6 run, mỗi tháng 7–12/2024 một run, đủ 8 nhánh, chạy ngày 07–08/12/2026 ở commit
`f08ce04`. Mỗi run được replay ngay sau khi xong.
- **Mẫu:** phủ 76/78 mẫu validation, đúng số mẫu có nhãn. Hai mẫu không có nhãn vì có ngày giao
  dịch không hưởng quyền trong cửa sổ: FPT 29/11/2024 và PNJ 30/09/2024.
- **Nhãn:** 17 UP, 59 DOWN.
- **Lượt gọi:** 947 lượt, tất cả đúng lược đồ, không lượt nào hỏng.
- **Máy ngủ:** máy ngủ khoảng 9 giờ giữa run tháng 8. Lượt gọi đang chạy lúc đó bị kéo dài, và
  quy tắc độ trễ của cấu hình đánh giá v1.2 đã loại nó (HAF và A7 dùng chung lượt này).
- **Đánh giá:** `outputs/final-evaluations-v11/20261211T065403Z-4d1970b8`, cấu hình đánh giá v1.2,
  6 khối tháng.

| Nhánh | UP / DOWN / ABSTAIN | Coverage | Macro-F1 | Balanced acc. | MCC | Có số không khớp |
|---|---|---:|---:|---:|---:|---:|
| Q3 | 41 / 35 / 0 | 1,00 | 0,50 | 0,57 | 0,12 | – |
| Q4 (fit trên phát triển) | 54 / 22 / 0 | 1,00 | 0,43 | 0,57 | 0,13 | – |
| L0 | 0 / 0 / 76 | 0,00 | – | – | – | – |
| L1 | 70 / 4 / 2 | 0,97 | 0,23 | 0,50 | −0,01 | 0,08 |
| D2 (không cổng) | 66 / 4 / 6 | 0,92 | 0,22 | 0,49 | −0,02 | 0,13 |
| L2 | 75 / 0 / 1 | 0,99 | 0,18 | 0,50 | 0,00 | 0,15 |
| HAF | 62 / 4 / 10 | 0,87 | 0,26 | 0,54 | 0,13 | 0,12 |
| A5 | 60 / 5 / 11 | 0,86 | 0,28 | 0,55 | 0,15 | 0,13 |
| A7 | 66 / 4 / 6 | 0,92 | 0,25 | 0,54 | 0,13 | 0,11 |

Mọi nhánh LLM có citation validity 1,00.

**Hướng trả lời:** mọi nhánh LLM gần như luôn chọn UP, trong khi 59/76 nhãn là DOWN. Vì vậy
Macro-F1 của chúng thấp hơn cả Q3 và Q4. Độ lệch UP đã thấy ở pilot v1.4 (L1, D2 và L2 chọn UP ở
31–36/39 mẫu phát triển). Ở validation, độ lệch đó gặp một giai đoạn phần lớn nhãn là DOWN.

**Confidence không tách được đúng với sai:** ECE 0,49–0,55, Brier 0,41–0,48.

**Ngưỡng chọn trên validation,** sẽ được áp nguyên cho test:
- **Abstention:** ngưỡng 0 cho mọi nhánh LLM. Không ngưỡng cao hơn nào cho Macro-F1 cao hơn trên
  mẫu được trả lời khi vẫn giữ coverage ≥ 0,5, nên ngưỡng này không thêm ABSTAIN nào.
- **Q4:** ngưỡng xác suất 0,657, balanced accuracy 0,57 trên validation.

**Chẩn đoán endpoint** (chưa phải kết quả, bootstrap theo 6 khối tháng):
- **RQ1:** D2 thấy 48% đoạn văn từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày, L1 thấy
  0%. Hiệu 0,48, khoảng [0,47; 0,49].
- **RQ2:** HAF trừ L2 trên mẫu cả hai cùng trả lời bằng +0,08, khoảng [0,02; 0,13]. HAF hơn chủ
  yếu vì có vài DOWN và ABSTAIN, còn L2 gần như toàn UP.
- **D2 trừ L1 (Macro-F1):** 0,00, khoảng [−0,06; 0,06].

**Horizon khác:**
- 1 phiên: các nhánh LLM 0,18–0,26, Q3 0,58.
- 20 phiên (55 mẫu có nhãn): HAF 0,44, A5 0,42, L2 0,30, Q3 0,54, Q4 0,60.

**Danh mục,** sau phí, từ 01/08/2024 tới 08/01/2025:
- Các nhánh LLM lỗ từ 6,8% tới 8,8% (HAF −7,4%, L2 −8,8%).
- Q3 −4,6%, Q4 −6,1%.
- Mua và giữ đều 13 mã −1,3%, VNINDEX −0,3%.

**Chi phí:** HAF dùng 5,8 lượt gọi mỗi mẫu, trung vị 137 giây mỗi mẫu (p95 169 giây). L2 mất 53
giây, L1 mất 23 giây.

Đây là số validation, chỉ dùng để chọn ngưỡng. Kết quả của khóa luận là số test.

**Khóa test:** ngày 11/12/2026, `final_test_lock --write` ghi `configs/final_test_lock.json` từ
đúng 6 run này. File khóa ghi:
- hash cấu hình, bộ prompt v1.4, cấu hình reports-only, cấu hình đánh giá v1.2 và cấu hình nhãn
  người;
- digest model;
- seal của từng run validation.

Từ đây prompt, quy tắc, ngưỡng và mẫu không đổi cho tập test.


## Tập test với prompt v1.4 (đã chạy, chưa đánh giá)

**Các run:** 12 run, mỗi tháng 1–12/2025 một run, đủ 8 nhánh, chạy ngày 11–13/12/2026 dưới
`configs/final_test_lock.json`. Mỗi tháng chạy đúng một lần và được replay ngay sau khi xong.
- **Mẫu:** 149 mẫu, mỗi mẫu nằm trong đúng một run.
- **Lượt gọi:** 1.931 lượt, tất cả đúng lược đồ ở lần gọi đầu, không lượt nào lỗi.
- **Runtime:** Ollama 0.40.21 cho mọi run, cùng phiên bản với 6 run validation.
- **Máy ngủ:** một lượt gọi của run tháng 1/2025 chạy xuyên qua một lần máy ngủ khoảng 42 giờ.
  Lượt đó vẫn trả lời đúng lược đồ. Quy tắc độ trễ của bộ đánh giá loại nó.

**Chưa có đánh giá nào trên tập test.** `data/test/final-pipeline-v1.0/manifest.json` ghi seal,
hash cấu hình, hash prompt, hash code, trạng thái lượt gọi và phiên bản Ollama của 12 run. File
này được ghi khi chưa đọc đầu ra test nào: không hướng dự báo, không nhãn, không chỉ số, không
nội dung phản hồi. Lúc đó đánh giá test còn phải chờ bản bật suy luận ở
[65-thinking-variant.md](65-thinking-variant.md) có khóa riêng. Bản đó đã dừng ở lượt thử runtime
cùng ngày 13/12/2026. Sau đó biến thể model Instruct ở
[66-instruct-variant.md](66-instruct-variant.md) được đăng ký, vẫn trước khi tập test được đánh
giá. Đánh giá test chờ biến thể này có khóa riêng hoặc dừng.

## Robustness chỉ với báo cáo

Protocol khóa một robustness chạy lại các nhánh đã chọn mà không có tin tức, vì timestamp tin
tức của nhà cung cấp chưa được xác minh. `configs/final_pipeline_reports_only_v1_0.json` chỉ được
khác cấu hình chính ở hai chỗ: không có loại tin tức nào, và chỉ có các nhánh L1, D2, L2, HAF (đủ
cho RQ1 và RQ2). Runner kiểm điều đó trước khi chạy.

```powershell
.\run.ps1 final-pipeline-reports-only --split development --months 2024-05
.\run.ps1 final-pipeline --replay outputs/final-runs/<run-id>
```

- **Cách chạy:** runner `final_pipeline_reports_only` chạy đúng các bước của pipeline v1.0.
- **Lưu run:** run nằm cùng thư mục `final-runs` với manifest không đổi, nên replay bằng lệnh của
  pipeline chính.
- **Đánh giá:** run này có hash cấu hình khác, nên được đánh giá riêng với các run chính.
- **Tập test:** cần file khóa test ghi hash cấu hình này ở khóa `reports_only_config_sha256`.

Chạy thử với model giả trên 2 mẫu tháng 5/2024: không có đoạn tin tức nào được truy xuất, chuyên
gia tin tức nhận "không có bằng chứng" mà không gọi model, nên HAF dùng 5 lượt gọi.

### Trên tập test: 10/12 tháng đã chạy, bị ngắt ngày 13/12/2026

Chuỗi robustness chạy từng tháng của năm 2025 dưới khóa test, ngay sau khi 12 run test chính
xong.

- **Đã xong:** tháng 1–10/2025, mỗi tháng một run, replay ngay sau khi xong, trên Ollama 0.40.21.
- **Bị ngắt:** run tháng 11/2025 `20261213T213816Z-baf75301`. Lúc 21:42 UTC ngày 13/12/2026,
  Windows Update tự khởi động lại máy. Run mới xong 1 mẫu, có 13 lượt gọi đúng lược đồ và 1 lượt
  bị cắt khi máy tắt. Thư mục run được giữ nguyên, không có seal, nên không đánh giá và không
  replay được.
- **Chưa chạy:** tháng 12/2025. Tháng 11/2025 phải chạy lại thành một run mới, có ghi lý do.

**Runtime đổi sau khi máy khởi động lại:** ngày 15/12/2026 ứng dụng Ollama tự cài bản 0.40.22
đã tải sẵn. Gửi lại 12 yêu cầu đã lưu của run validation tháng 7/2024 (chạy trên 0.40.21) tới
bản 0.40.22: chỉ 2/12 phản hồi giống hệt văn bản cũ. 3 yêu cầu có hướng dự báo đều giữ nguyên
hướng và độ tin cậy. Số lớp model đặt trên GPU không đổi (26/37). Vì vậy bản 0.40.22 không được
coi là tương đương, và các tháng còn lại chưa được chạy trên nó.

### Kết quả trên 10 tháng đã niêm phong (từng phần)

Ngày 22/12/2026. Lượt đánh giá `20261222T002820Z-fd9fb92f` dùng bộ đánh giá v1.0 (chỉ endpoint
chính) trên 10 run đã niêm phong của tháng 1–10/2025, tổng 125 mẫu. SHA-256 của kết quả là
`74b489a7d18a5c10fda11e1827cdcffa9af074521876c5207db3cb0d8cb26384`.

- **Chỉ là từng phần:** tháng 11 và 12/2025 chưa có run. Ollama 0.40.21 không còn trên máy, và
  pipeline chính chỉ gọi cổng 11434, nơi ứng dụng Ollama đã cài tự cập nhật. Có chạy nốt hay
  không là quyết định của người làm luận văn.
- **Không phải kết quả chính:** đây là robustness đã đăng ký, trên 125 mẫu thay vì 149, và không
  có tin tức. Nó không thay endpoint chính ở [tài liệu 64](64-final-evaluation.md).
- **Bộ đánh giá:** v1.0, nên không có chỉ số phụ v1.2 (danh mục, Brier, ngưỡng abstention).
  Holm tính trên ba endpoint, RQ3 vẫn chờ nhãn người.

| Endpoint | Ước lượng | Khoảng tin cậy 95% | p (Holm) | Kết luận |
|---|---:|---|---:|---|
| RQ1: tỷ lệ đoạn văn chưa khả dụng mà D2 thấy, trừ của L1 | 0,320 | [0,237; 0,420] | < 0,001 | Khác biệt |
| RQ2: Macro-F1 của HAF trừ của L2, trên mẫu cả hai cùng trả lời | +0,176 | [0,030; 0,310] | 0,007 | Khác biệt |

| Nhánh | Trả lời / 125 | Macro-F1 | MCC | Balanced accuracy | Lỗi số |
|---|---:|---:|---:|---:|---:|
| Q4 logistic giá | 125 | 0,443 | −0,085 | 0,460 | — |
| L1 RAG có cổng | 112 | 0,361 | −0,074 | 0,481 | 0,095 |
| D2 RAG không cổng (chẩn đoán) | 114 | 0,380 | 0,159 | 0,525 | 0,112 |
| L2 một agent | 121 | 0,358 | 0,124 | 0,516 | 0,168 |
| HAF phân cấp | 91 | 0,511 | 0,110 | 0,545 | 0,150 |

- **RQ1** lặp lại kết quả chính: không có cổng thời gian, D2 thấy 32% đoạn văn từ tài liệu chưa
  khả dụng hoặc chưa chứng minh được ngày, L1 thấy 0%.
- **RQ2 khác kết quả chính** (−0,011, chưa kết luận). Khi không có tin tức, HAF hơn L2 trên các
  mẫu cả hai cùng trả lời. Nhưng HAF trả lời ít hơn nhiều (91 so với 121 mẫu), nên phần hơn này
  có thể đến từ việc HAF bỏ qua các mẫu khó. Robustness này không đổi kết luận RQ2 chính.
- **Trích dẫn:** tỷ lệ trích dẫn hợp lệ 1,0 ở mọi nhánh LLM.

## Giới hạn

- Thời gian: khoảng 12 giây mỗi lượt gọi khi model đã nạp; khoảng 17 lượt mỗi mẫu sau khi dùng
  lại các lượt gọi trùng.
- Q4 (logistic trên giá) cần fit trên tập phát triển và chọn ngưỡng trên validation, nên được
  tính ở bước đánh giá, không ở runner.
- Ngưỡng abstention theo confidence được chọn trên validation, ở bước đánh giá.
