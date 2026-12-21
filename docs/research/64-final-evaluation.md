# 64 — Bộ đánh giá thực nghiệm cuối v1.0 và v1.1

Ngày 30/11/2026. Bộ đánh giá đọc các run đã niêm phong của
[pipeline cuối](63-final-pipeline.md) và đọc nhãn từ panel giá đã ghim. Đây là bước duy nhất
đọc nhãn. Nó từ chối run bị ngắt (`INTERRUPTED.json`), run có hash khác niêm phong, và tập
test khi chưa có `configs/final_test_lock.json`.

```powershell
.\run.ps1 final-evaluation --runs <run-id>[,<run-id>]
.\run.ps1 final-evaluation-v11 --runs <run-id>[,<run-id>]
```

## v1.0: endpoint chính

| Phần | Cách tính |
|---|---|
| RQ1 | Tỷ lệ đoạn văn từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày mà D2 thấy, trừ tỷ lệ đó của L1 |
| RQ2 | Macro-F1 của HAF trừ Macro-F1 của L2, trên mẫu cả hai cùng trả lời |
| RQ3 | Chờ nhãn người, chưa tính |
| Khoảng tin cậy | Bootstrap 2.000 lần theo khối tháng quyết định (mọi mã, mọi nhánh của tháng), seed 20261127; khoảng chứa 0 là chưa kết luận |
| Hiệu chỉnh | Holm trên ba endpoint |
| Q4 | Logistic trên `return_5`, `return_20`, `return_60`, `volatility_20` (chuẩn hóa theo tập phát triển), fit trên phát triển, ngưỡng tối đa balanced accuracy trên validation |

## v1.1: chỉ số phụ đã đăng ký trước

Module `final_evaluation_v11` gọi nguyên v1.0 cho endpoint chính và thêm các chỉ số phụ của
protocol. Mọi lựa chọn của chúng nằm trong `configs/final_evaluation_v1_2.json`, ghi trước khi
có run validation hay test nào. Hash cấu hình và hai file code được chép vào mỗi lần đánh giá.
Bản v1.2 chỉ khác bản v1.1 ở quy tắc loại độ trễ (xem mục cuối).

| Chỉ số | Cách tính |
|---|---|
| Danh mục của nhánh dự báo | UP mở một suất 1/N ở giá mở cửa s0 và đóng ở giá đóng cửa s4; DOWN và ABSTAIN giữ tiền mặt lãi 0. N là số mẫu có nhãn của tháng đó. Giá thô VND. NAV được đánh giá theo từng phiên |
| Phí | 15 bps mỗi chiều và 10 bps thuế bán, theo nguồn ở [tài liệu 45](45-execution-cost-components.md). Báo cả lợi suất trước phí |
| Q0 | Mua đều 13 mã ở giá mở cửa s0 đầu tiên của tập, giữ tới giá đóng cửa s4 cuối, giá đã điều chỉnh của vendor, cùng phí |
| Q2 | Chỉ số giá VNINDEX trên cùng đoạn phiên, không phí |
| Sharpe, drawdown, turnover | Sharpe từ lợi suất ngày, 252 phiên mỗi năm, lãi phi rủi ro 0; drawdown lớn nhất trên NAV ngày; turnover là tổng giá trị mua và bán chia NAV trung bình |
| Brier, ECE | p_UP = confidence nếu UP, 1 − confidence nếu DOWN; chỉ mẫu có trả lời; ECE 10 khoảng đều |
| Độ trễ, lượt gọi | p50/p95 theo hạng gần nhất cho từng lượt gọi và cho từng mẫu khi nhánh chạy riêng (tính cả lượt dùng lại). Lượt gọi bị loại khỏi độ trễ và đếm riêng khi thời gian thực vượt thời gian model tự báo hơn 60 giây, hoặc khi tốc độ sinh dưới 5 token/giây (máy ngủ) |
| Ngưỡng abstention | Với mỗi nhánh LLM, chọn ngưỡng confidence trên validation: Macro-F1 cao nhất trên mẫu có trả lời, coverage ≥ 0,5, hòa thì lấy ngưỡng thấp nhất. Áp dụng như phân tích chọn lọc phụ; endpoint chính vẫn dùng hướng của chính nhánh |
| D2 thổi phồng chỉ số | Macro-F1 của D2 trừ của L1 trên mẫu cả hai cùng trả lời, bootstrap như trên |
| Horizon 1 và 20 phiên | Chấm cùng dự báo với nhãn ở horizon khác; cùng quy tắc purge, thiếu hoặc cách ly bar, GDKHQ và giá vào |

Endpoint chính dùng hướng gốc vì protocol định nghĩa RQ2 trên mẫu cả hai nhánh cùng trả lời.
Nếu ngưỡng chọn trên validation được áp cho cả endpoint chính, tập mẫu so sánh sẽ phụ thuộc
một lựa chọn phụ.

## Nhãn người cho RQ3

`final_claim_labels` lo phần chuẩn bị cho nhãn người, nhưng không bao giờ tự ghi nhãn. Cấu hình
`configs/final_claim_labels_v1_0.json` đã rút trước 30/149 mẫu test có nhãn bằng seed 20261127.
Lượt rút chỉ dựa vào lịch và trạng thái nhãn, không đọc giá trị nhãn, và diễn ra khi chưa có
đầu ra test nào. Lệnh `--draw` kiểm lại lượt rút.

```powershell
.\run.ps1 final-claim-labels --draw
.\run.ps1 final-claim-labels --export <test-run-id>,<test-run-id>,...
.\run.ps1 final-claim-labels --score <sheets-run-id> --labels <labels.csv> --relabels <relabels.csv>
.\run.ps1 final-evaluation-v11 --runs <validation-run-ids>,<test-run-ids> --claim-scores <scores-run-id>
```

- **Xuất bảng chấm** (chỉ từ các run test đã khóa): mỗi dòng là một nhận định cuối của HAF hoặc
  A5, kèm đúng các dòng bằng chứng mà lượt quyết định đã gửi cho model.
  - Tập test chạy mỗi tháng một run như validation, nên `--export` nhận danh sách run. Các run
    phải dùng đúng cấu hình và bộ prompt của file khóa, và mỗi mẫu chỉ nằm trong một run.
    Bản trước ngày 13/12/2026 chỉ nhận một run. Thay đổi này được làm trước khi đọc bất kỳ
    đầu ra test nào, và không đổi mẫu đã rút, rubric, seed hay thứ tự dòng.
  - Nhận định giống hệt nhau của hai nhánh trên cùng một mẫu được gộp thành một dòng.
  - Thứ tự các dòng được xáo, và bảng không ghi tên nhánh.
  - 20% số dòng được rút sẵn vào một bảng chấm lại, với mã dòng mới.
- **Nhãn:** `supported`, `contradicted`, `insufficient` hoặc `not_factual`.
- **Tỷ lệ không có căn cứ:** số nhận định `contradicted` hoặc `insufficient` chia cho số nhận định
  có nội dung kiểm được.
- **RQ3:** HAF trừ A5, bootstrap theo khối tháng. Khi có điểm này, bộ đánh giá v1.1 chạy Holm
  trên cả ba endpoint của tập test.
- **Chấm lại:** báo tỷ lệ trùng khớp thô giữa hai lần chấm.

Run phát triển cho thấy lượt tổng hợp của HAF vẫn có thể viết nhận định mà verifier không cho
qua, vì nó thấy toàn bộ bằng chứng. Ví dụ, ở một mẫu ACB tháng 8/2023, verifier chỉ cho 1 nhận
định qua nhưng quyết định cuối có 3 nhận định. Đây là hành vi của pipeline đã đóng băng, và RQ3
đo đúng hành vi đó.

## Khóa test

`final_test_lock` ghi `configs/final_test_lock.json` đúng một lần, sau validation, và không bao
giờ ghi đè. `--check` kiểm cùng các điều kiện mà không ghi gì.

```powershell
.\run.ps1 final-test-lock --check --validation-runs <run-id>[,<run-id>]
.\run.ps1 final-test-lock --write --validation-runs <run-id>[,<run-id>]
```

Điều kiện để mở khóa:
- **Các run validation:**
  - đã niêm phong, không bị ngắt, không phải run thử với model giả;
  - dùng đúng cấu hình chính và bộ prompt đã đóng băng;
  - chạy đủ các nhánh đã đăng ký;
  - phủ mọi mẫu validation có nhãn, mỗi mẫu đúng một lần.
- **Robustness chỉ báo cáo:** cấu hình của nó chỉ khác cấu hình chính ở tin tức và danh sách nhánh.
- **Mẫu nhãn người:** mẫu đã đăng ký phải khớp lượt rút của nó.

File khóa ghi các hash sau:
- protocol, cấu hình chính và bộ prompt;
- cấu hình robustness (`reports_only_config_sha256`);
- cấu hình đánh giá v1.1 và cấu hình nhãn người;
- digest của model;
- các run validation cùng seal của chúng.

Hai runner đọc file này trước khi chạy tập test. Bộ đánh giá v1.1 chỉ chấm tập test khi dùng
đúng cấu hình đánh giá và đúng các run validation đã ghi trong khóa. Nhờ đó, ngưỡng abstention
không thể được chọn lại từ một run validation khác.

[Biến thể có suy luận](65-thinking-variant.md) được đăng ký với file khóa riêng,
`configs/final_test_lock_thinking_v1_0.json`. Biến thể đã dừng ở lượt thử runtime ngày
13/12/2026, nên file khóa đó không được ghi. [Biến thể model Instruct](66-instruct-variant.md)
có file khóa riêng, `configs/final_test_lock_instruct_v1_0.json`, ghi ngày 21/12/2026 từ sáu run
validation của biến thể. Bộ đánh giá v1.1 nhận tên file
khóa cần kiểm; mặc định là khóa chính. Manifest của lượt đánh giá có test ghi hash file khóa đã
dùng.

## Kết quả tập test của thí nghiệm chính (chưa có RQ3)

Ngày 21/12/2026. Lượt đánh giá `20261221T134800Z-f3e6818d` dùng cấu hình v1.2, khóa chính, 6 run
validation và 12 run test đã ghi trong khóa. SHA-256 của kết quả là
`665a28fb47d8735a35bcaabb3a92f92291b9b3f2b0a2c2475c293197d368ac17`.

- **Thứ tự:** lượt này chạy sau khi khóa riêng của biến thể Instruct được ghi (12:46 UTC cùng
  ngày), đúng thứ tự đã đăng ký. Trước đó không có lượt đánh giá nào đọc đầu ra test.
- **RQ3:** vẫn chờ nhãn người. Khi có điểm nhãn, bộ đánh giá chạy lại với `--claim-scores`.
  Ước lượng RQ1 và RQ2 không đổi, nhưng giá trị p sau hiệu chỉnh Holm sẽ tính lại trên ba
  endpoint.
- **Nhãn của tập test:** 77 UP và 72 DOWN trên 149 mẫu. Nhãn của validation lệch hẳn về DOWN
  (17 UP, 59 DOWN).

### Endpoint chính

| Endpoint | Ước lượng | Khoảng tin cậy 95% | p | Kết luận |
|---|---:|---|---:|---|
| RQ1: tỷ lệ đoạn văn chưa khả dụng mà D2 thấy, trừ của L1 | 0,329 | [0,271; 0,388] | < 0,001 | Khác biệt |
| RQ2: Macro-F1 của HAF trừ của L2, trên mẫu cả hai cùng trả lời | −0,011 | [−0,117; 0,099] | 0,816 | Chưa kết luận |

- **RQ1:** cổng thời gian có tác dụng rõ. Nhánh D2 không có cổng thấy 32,9% đoạn văn từ tài liệu
  chưa công bố, còn L1 có cổng thấy 0%.
- **RQ2:** ưu thế của HAF trên validation (+0,082, khoảng [0,020; 0,135]) không lặp lại trên test.

### Từng nhánh trên tập test

| Nhánh | Trả lời | UP / DOWN / ABSTAIN | Macro-F1 | MCC | Balanced accuracy | Danh mục sau phí |
|---|---:|---|---:|---:|---:|---:|
| Q3 momentum 20 phiên | 149 | 74 / 75 / 0 | 0,483 | −0,033 | 0,483 | +3,1% |
| Q4 logistic giá | 149 | — | 0,460 | −0,039 | 0,483 | −5,1% |
| L1 RAG có cổng | 139 | 124 / 15 / 10 | 0,377 | −0,103 | 0,468 | −6,8% |
| D2 RAG không cổng (chẩn đoán) | 149 | 139 / 10 / 0 | 0,445 | 0,170 | 0,543 | −5,0% |
| L2 một agent | 147 | 140 / 7 / 2 | 0,386 | 0,037 | 0,508 | −6,0% |
| HAF phân cấp | 129 | 101 / 28 / 20 | 0,386 | −0,168 | 0,431 | −3,3% |
| A5 HAF không verifier | 129 | 100 / 29 / 20 | 0,392 | −0,155 | 0,435 | −3,2% |
| A7 HAF không công cụ báo cáo | 131 | 101 / 30 / 18 | 0,453 | −0,035 | 0,485 | −1,2% |

- **Mốc so sánh danh mục** cùng giai đoạn (3/2/2025–9/1/2026): VNINDEX +48,4%, mua và giữ đều 13
  mã +21,1%.
- **L0** (model không có bằng chứng) trả ABSTAIN ở cả 149 mẫu.
- **Theo Macro-F1, không nhánh LLM nào hơn hai baseline giá Q3 và Q4.** Theo balanced accuracy,
  chỉ L2 (0,508) và D2 (0,543) vượt 0,5 một chút, tức vẫn gần mức đoán ngẫu nhiên; D2 lại là
  nhánh có rò rỉ.
- **Các nhánh LLM chọn UP ở 67–94% số mẫu,** trong khi nhãn UP chỉ chiếm 52%.
- **Ngưỡng abstention** chọn trên validation là 0 cho mọi nhánh LLM, nên không thêm ABSTAIN nào.
  Ngưỡng Q4 là 0,657.

### Chỉ số phụ

- **Mức thổi phồng do rò rỉ:** Macro-F1 của D2 cao hơn L1 0,075, khoảng [0,003; 0,158], p = 0,043.
  Trên validation chênh lệch này bằng 0. Đây là chỉ số phụ, không hiệu chỉnh Holm; nó khớp với
  việc thông tin tương lai giúp nhánh không có cổng, nhưng một chỉ số phụ không đủ để kết luận.
- **Hiệu chỉnh xác suất của HAF:** Brier 0,330, ECE 0,294 trên 129 mẫu trả lời, tức độ tin cậy
  model nêu ra không khớp với tỷ lệ đúng.
- **Trích dẫn:** tỷ lệ trích dẫn hợp lệ 0,998–1,0 ở mọi nhánh LLM; tỷ lệ lỗi số 0,10–0,20.
- **Kỳ hạn 20 phiên (robustness):** HAF đạt Macro-F1 0,510 trên 110 mẫu trả lời trong 129 mẫu có
  nhãn ở kỳ hạn này.
- **Vận hành:** 1.931 lượt gọi đều đúng lược đồ. HAF cần khoảng 5,9 lượt gọi và 134 giây cho mỗi
  mẫu (trung vị), L2 khoảng 2 lượt và 50 giây.

## Giới hạn

- Phí chưa phải toàn bộ chi phí: chưa có trượt giá, lô 100 cổ phiếu, thanh khoản hay biên độ
  trần/sàn. Một lệnh mở ở giá mở cửa có thể không khớp được khi giá chạm trần.
- Q0 giữ cổ phiếu suốt kỳ, còn các nhánh dự báo chỉ giữ 5 phiên mỗi tháng. Vì vậy hai bên khác
  mức phơi nhiễm thị trường. Q0 dùng giá điều chỉnh, các nhánh dự báo dùng giá thô; cửa sổ của
  nhánh dự báo không có GDKHQ nên không cần điều chỉnh.
- Q2 là chỉ số giá, không tính cổ tức.

## Đánh giá trên toàn tập phát triển

Lần chạy thử đầu dùng tháng 7 và 8/2023 (25 mẫu). Sau đó bộ đánh giá chạy trên cả 12 run phát
triển với prompt v1.2 (154 mẫu). Số liệu nằm ở [tài liệu 63](63-final-pipeline.md); chúng là
chẩn đoán, không phải kết quả.

Lần đánh giá đầu với cấu hình v1.1 (`20261130T103639Z-4444b6e5`) không loại được lượt gọi kéo
dài 14 giờ của run tháng 7/2023. Lý do là đồng hồ của Ollama cũng chạy trong lúc máy ngủ, nên
thời gian model tự báo dài gần bằng thời gian thực. Cấu hình v1.2 thêm ngưỡng tốc độ sinh tối
thiểu 5 token/giây, khoảng một phần ba trung vị 14,4 token/giây trên tập phát triển.
- **Lượt gọi bị loại:** 7 lượt, đều thuộc run tháng 7/2023.
- **Ảnh hưởng:** mọi chỉ số khác giữ nguyên.
- **Lưu trữ:** lần đánh giá v1.1 được giữ làm lịch sử. Bản thay thế là `20261130T104110Z-71269fd2`.
- **Phạm vi thay đổi:** chỉ quy tắc loại độ trễ. Quy tắc này không dùng nhãn và được sửa trước
  mọi run validation.

Ngưỡng abstention vẫn chờ run validation.
