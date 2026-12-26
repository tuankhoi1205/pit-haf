# 66 — Biến thể model Instruct: thí nghiệm đăng ký bổ sung

Ngày 13/12/2026. Tài liệu này đăng ký một thí nghiệm chạy cạnh thí nghiệm chính v1.4. Nó được
viết trước khi có lượt đánh giá nào đọc đầu ra của tập test, và trước khi có lượt gọi nào tới
model của biến thể. Thí nghiệm chính không đổi: [khóa test](64-final-evaluation.md) ghi ngày
11/12/2026 vẫn nguyên, và kết quả của nó vẫn là kết quả chính của khóa luận.

## Runtime từ ngày 20/12/2026: bản Ollama 0.40.24 cố định

Mục này được ghi ngày 20/12/2026, trước lượt gọi model đầu tiên trên 0.40.24. Nó thay phần
"chạy toàn bộ trên 0.40.22" của mục ngay bên dưới; các phần khác của mục đó vẫn đúng.

- **Chuyện đã xảy ra:** ngày 18/12 máy tắt đột ngột khi pilot đang ở tháng 5/2024 (Windows ghi
  nhận một lần tắt không đúng cách). Khi máy bật lại ngày 19/12, Ollama tự lên bản 0.40.24.
- **Đã chạy trên 0.40.22:** lượt thử một mẫu và hai tháng pilot 9/2023 và 1/2024 (26 mẫu), đều
  đã niêm phong. Run tháng 5/2024 `20261218T081927Z-d92bbe68` bị cắt sau 7 mẫu; nó không được
  niêm phong và được giữ nguyên.
- **Bản 0.40.24 cố định:** thư mục chương trình Ollama 0.40.24 đang cài được sao chép vào
  `outputs/ollama-0.40.24` và chạy thành một server riêng ở `127.0.0.1:11435`. Bản sao không có
  trình tự cập nhật, nên Ollama đã cài có lên bản mới thì runtime của biến thể vẫn không đổi.
  Bản sao bỏ thư viện ROCm (cho GPU AMD, máy này không dùng). SHA-256 của `ollama.exe` là
  `2740607a6d0898948e645f9fcef03c1c213371938c845fbfa2aad991a8459045`. Thiết lập của server
  này giống server đã cài, chỉ khác cổng.
- **Runner:** có thêm tùy chọn `--ollama-url` để trỏ tới server đó. Yêu cầu gửi đi không đổi và
  có test cho điều này. Mỗi run ghi địa chỉ server vào `variant.json` và phiên bản server vào
  thư mục `model`. Vì runner đổi, hash runner trong các run trên 0.40.22 khác các run sau.
- **Pilot:** tháng 5/2024 được chạy lại thành một run mới trên 0.40.24. Hai tháng pilot trên
  0.40.22 không chạy lại. Điều kiện dừng (dưới 90% lượt gọi đúng lược đồ) được tính trên mọi
  lượt gọi đã ghi của lượt thử và pilot, kể cả run bị cắt.
- **Validation và test:** chạy trên chính server 0.40.24 này. Khóa riêng ghim 0.40.24.
- **Đo riêng yếu tố runtime:** như mục bên dưới, nhưng trên 0.40.24 thay cho 0.40.22.
- **Hệ quả không đổi:** thí nghiệm chính chạy trên 0.40.21, nên phép so sánh giữa hai bản vẫn
  lẫn hai yếu tố model và phiên bản runtime.

## Runtime đăng ký ngày 18/12/2026: Ollama 0.40.22

Mục này được ghi ngày 18/12/2026, trước lượt gọi đầu tiên tới model Instruct.

- **Chuyện đã xảy ra:** máy bị Windows Update khởi động lại ngày 13/12 và Ollama tự lên bản
  0.40.22. Bản này cho văn bản khác bản 0.40.21 trên các yêu cầu đã lưu (xem
  [tài liệu 63](63-final-pipeline.md), mục robustness trên tập test). Bản 0.40.21 không còn trên
  máy và không được khôi phục.
- **Biến thể chạy toàn bộ trên Ollama 0.40.22:** lượt thử, pilot, validation và test. Khóa riêng
  ghim 0.40.22, và runner từ chối chạy test trên phiên bản khác.
- **Hệ quả:** thí nghiệm chính đã chạy trên 0.40.21, nên phép so sánh giữa hai bản lẫn hai yếu
  tố: model và phiên bản runtime.
- **Đo riêng yếu tố runtime:** chạy lại tập validation với cấu hình chính (model `qwen3:4b`, bốn
  nhánh L1, D2, L2, HAF) trên 0.40.22. Với từng nhánh L1, L2, HAF, báo tỷ lệ mẫu cho cùng hướng
  với run validation trên 0.40.21 và hiệu Macro-F1 trên các mẫu cả hai cùng trả lời. Đây là
  chẩn đoán trên validation, không đụng tập test và không phải điều kiện của khóa. Khác biệt
  giữa bản Instruct và bản chính được đọc cạnh mức nhiễu này.
- **Robustness của thí nghiệm chính:** hai tháng còn thiếu (11 và 12/2025) chưa chạy. Chúng không
  chặn biến thể.

## Vì sao có biến thể này

Model đã ghim ở thí nghiệm chính là Qwen3-4B-Thinking-2507, được gọi với `think: false` và một
lược đồ JSON. Tức là một model suy luận đang được dùng mà không có bước suy luận.

- [Biến thể bật suy luận](65-thinking-variant.md) đã thử và dừng ở lượt thử runtime: model dùng
  hết ngân sách đầu ra cho phần suy luận, chỉ 3/10 lượt gọi ra câu trả lời.
- Biến thể này hỏi cùng câu hỏi theo hướng ngược lại. Nó dùng Qwen3-4B-Instruct-2507, model cùng
  họ, cùng kích thước và cùng mức lượng tử hóa Q4_K_M, được huấn luyện để trả lời thẳng.

Câu hỏi của nó: "cùng pipeline, cùng prompt, cùng bằng chứng, kết quả có khác đi khi model được
dùng đúng chế độ nó được huấn luyện không".

## Những gì đã biết và chưa biết lúc đăng ký

| Đã xem | Chưa xem |
|---|---|
| Kết quả tập phát triển và validation của v1.4: các nhánh LLM gần như luôn trả UP, Macro-F1 0,18–0,28, thấp hơn baseline momentum 0,50 | Mọi hướng dự báo, nhãn và chỉ số của tập test |
| Kết quả lượt thử runtime của biến thể bật suy luận, trên một mẫu phát triển | Nội dung phản hồi của các run test |
| Số lượt gọi, trạng thái lược đồ và thời điểm của các run test đã chạy và đang chạy | Mọi đầu ra của model Instruct: lúc đăng ký model mới được tải về, chưa được gọi |

Biến thể được thiết kế sau khi thấy kết quả validation của v1.4. Nó không được thiết kế sau khi
thấy tập test. Lệnh khóa của biến thể từ chối ghi khi đã có một lượt đánh giá niêm phong chứa mẫu
test, hoặc khi phiếu chấm RQ3 đã được xuất từ run test.

## Cấu hình

`configs/final_pipeline_instruct_v1_0.json` chỉ được khác cấu hình chính ở các trường sau. Runner
kiểm điều đó trước mỗi lần chạy.

| Trường | Chính v1.4 | Biến thể |
|---|---|---|
| `model.name` | `qwen3:4b` | `qwen3:4b-instruct-2507-q4_K_M` |
| `model.digest` | `359d7dd4…` | `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0` |
| `arms` | 8 nhánh | L1, D2, L2, HAF |

- **Giữ nguyên:** bộ prompt v1.4, lược đồ đầu ra, cổng thời gian, truy xuất, công cụ dòng BCTC,
  `think: false`, cửa sổ ngữ cảnh 4.096, ngân sách đầu ra 512 token, thời gian chờ 300 giây,
  seed 42, temperature 0, không thử lại.
- **Bốn nhánh:** đủ cho RQ1 (D2 so với L1) và RQ2 (HAF so với L2). Các ablation A5, A7 và nhánh
  L0 không chạy lại.

## Thứ tự và điều kiện dừng

1. **Thử runtime trên một mẫu phát triển,** sau khi chuỗi robustness trên tập test của thí nghiệm
   chính chạy xong, để không làm nhiễu các run đó.
2. **Chạy thử trên tập phát triển** với 39 mẫu của các tháng 9/2023, 1/2024 và 5/2024, là các
   tháng đã dùng cho pilot v1.4.
3. **Điều kiện dừng sau bước 1 và 2:** dừng biến thể nếu dưới 90% lượt gọi đúng lược đồ. Khi
   dừng, lý do được ghi vào tài liệu này và thí nghiệm chính không bị ảnh hưởng.
4. **Hướng dự báo ở bước 2 không phải điều kiện dừng.** Biến thể chạy tiếp dù kết quả chạy thử
   lệch UP hay không, tốt hơn hay kém hơn bản chính.
5. **Không chỉnh gì sau bước 2.** Prompt và mọi thiết lập model giữ nguyên như bảng trên.
6. **Validation:** 6 tháng 7–12/2024, 76 mẫu có nhãn, trên cùng một phiên bản Ollama.
7. **Khóa riêng:** `configs/final_test_lock_instruct_v1_0.json`, ghi một lần và không ghi đè.
8. **Sau khi có khóa riêng,** hoặc sau khi biến thể dừng, mới đánh giá tập test của thí nghiệm
   chính. Tập test của biến thể chạy đúng một lần dưới khóa riêng.
9. **Một vòng duy nhất.** Sau biến thể này không đăng ký thêm biến thể nào trước khi tập test
   được đánh giá.

## Kết quả bước 1 và 2: biến thể chạy tiếp

Ghi ngày 21/12/2026. Mục này chỉ có số liệu của tập phát triển.

- **Điều kiện dừng không kích hoạt:** 452/453 lượt gọi có kết quả là đúng lược đồ (99,8%), trong
  khi ngưỡng dừng là dưới 90%. Lượt thất bại duy nhất, và một lượt chưa kịp có kết quả, đều nằm
  trong run bị cắt khi máy tắt ngày 18/12.
- **Không phản hồi nào có phần suy luận.** Mỗi lượt gọi mất khoảng 22 giây.
- **Run:** lượt thử `20261218T064517Z-2e691d7f` (1 mẫu) và pilot 9/2023
  `20261218T064954Z-f1c90310`, 1/2024 `20261218T073326Z-c8a6d477` chạy trên 0.40.22; pilot 5/2024
  `20261220T035332Z-789624f5` chạy trên 0.40.24. Ba run pilot đã niêm phong, replay khớp, và cả
  374 lượt gọi của chúng đều đúng lược đồ.
- **Hướng dự báo trên 39 mẫu pilot** được ghi lại để tham khảo. Theo bước 4 và 5, nó không phải
  điều kiện dừng và không dùng để chỉnh gì.

| Nhánh | UP | DOWN | ABSTAIN |
|---|---:|---:|---:|
| L1 | 33 | 5 | 1 |
| D2 | 39 | 0 | 0 |
| L2 | 25 | 11 | 3 |
| HAF | 28 | 6 | 5 |

## Run bị máy làm gián đoạn

Quy tắc này được ghi ngày 21/12/2026, trước khi áp dụng lần nào. Nó dùng cho validation và test
của biến thể, và không nhìn hướng dự báo.

- **Run chưa niêm phong** vì máy tắt giữa chừng được giữ nguyên, không vào khóa hay đánh giá, và
  tháng đó chạy lại thành run mới. Đến nay có hai run như vậy: pilot 5/2024
  `20261218T081927Z-d92bbe68` và validation 9/2024 `20261220T062918Z-28f0d425` (máy tắt ngày
  20/12 khi run mới xong 3 mẫu).
- **Run đã niêm phong nhưng có lượt gọi bị hệ điều hành treo** cũng chạy lại. Dấu hiệu là một
  lượt gọi không đúng lược đồ có thời gian ghi nhận dài hơn 330 giây, tức thời gian chờ của cấu
  hình cộng 30 giây. Thời gian chờ tự kết thúc lượt gọi ở 300 giây, nên con số lớn hơn chỉ xuất
  hiện khi tiến trình bị treo, ví dụ lúc máy ngủ. Run đó được giữ và liệt kê cùng lý do.
- **Hai run validation đã xong** (7/2024 `20261220T044731Z-72a44373` và 8/2024
  `20261220T053711Z-7399280f`) không có lượt gọi nào như vậy: 252 lượt gọi đều đúng lược đồ,
  lượt lâu nhất 51 giây.

## Validation đã chạy và khóa riêng đã ghi

Ghi ngày 21/12/2026.

| Tháng | Run | Mẫu có nhãn | Lượt gọi |
|---|---|---:|---:|
| 7/2024 | `20261220T044731Z-72a44373` | 13 | 126 |
| 8/2024 | `20261220T053711Z-7399280f` | 13 | 126 |
| 9/2024 | `20261221T092244Z-94cbcd53` | 12 | 116 |
| 10/2024 | `20261221T100728Z-c0a9e203` | 13 | 126 |
| 11/2024 | `20261221T111250Z-5342e927` | 12 | 116 |
| 12/2024 | `20261221T115653Z-d375662a` | 13 | 127 |

- **Chất lượng lượt gọi:** cả 737 lượt gọi đều đúng lược đồ, không phản hồi nào có phần suy luận,
  lượt lâu nhất 51 giây. Không run nào có lượt gọi bị treo theo quy tắc ở mục trên.
- **Runtime:** sáu run đều gọi bản Ollama 0.40.24 cố định và cùng một phiên bản runner. Mỗi run
  đã niêm phong và replay khớp.
- **Khóa riêng:** `configs/final_test_lock_instruct_v1_0.json`, ghi lúc 12:46 UTC ngày 21/12/2026,
  SHA-256 `5813b91c7907f5e2f237fada5b5d0814f77d5e7b083b3defc47766e52aa70497`. Nó ghim cấu hình của
  biến thể, bộ prompt v1.4, cấu hình đánh giá, tên và digest model, Ollama 0.40.24 và niêm phong
  của sáu run trên.
- **Khóa được ghi trước khi đánh giá validation của biến thể.** Lúc ghi khóa chưa có lượt đánh
  giá nào đọc đầu ra validation của biến thể hay đầu ra test của bất kỳ bản nào.
- **Từ đây:** tập test của thí nghiệm chính được đánh giá, và tập test của biến thể chạy đúng
  một lần dưới khóa này.

## Kết quả tập test của biến thể

Ghi ngày 22/12/2026. Đây là phân tích phụ đã đăng ký. Kết quả chính của khóa luận vẫn là kết quả
v1.4 ở [tài liệu 64](64-final-evaluation.md).

- **Run:** 12 tháng của năm 2025, mỗi tháng chạy đúng một lần dưới khóa riêng, trên Ollama 0.40.24
  cố định. Có 149 mẫu và 1.474 lượt gọi, tất cả đúng lược đồ, không phản hồi nào có phần suy luận,
  lượt lâu nhất 62 giây. Mỗi run đã niêm phong, replay khớp, và không có lượt gọi bị treo. Danh sách
  run nằm ở `data/test/final-pipeline-instruct-v1.0/`.
- **Đánh giá:** `20261222T093352Z-e79ca712`, SHA-256 của kết quả
  `2e9cdf6ef9b27586ef2053bc8458b1e20652b9dedf2e700dac1fa2d4eb65150c`.
- **So với bản chính:** `20261222T093626Z-166c4ae6`, SHA-256 của kết quả
  `cfd947c2ae647e22f1725dc9f2d1c9fd1eac75dd9c51ebddfd938c9c75fdbcb4`.

### So sánh đã đăng ký: Macro-F1 của biến thể trừ của bản chính

Tính trên các mẫu cả hai bản cùng trả lời; bootstrap theo 12 khối tháng.

| Nhánh | Mẫu chung | Bản chính | Biến thể | Hiệu | Khoảng 95% | p | p sau Holm | Cùng hướng |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| L1 | 139 | 0,377 | 0,390 | +0,013 | [0,000; 0,025] | 0,073 | 0,073 | 91,3% |
| L2 | 144 | 0,392 | 0,494 | +0,102 | [0,014; 0,182] | 0,016 | 0,042 | 81,2% |
| HAF | 122 | 0,377 | 0,466 | +0,088 | [0,014; 0,168] | 0,014 | 0,042 | 62,4% |

"Cùng hướng" tính trên cả 149 mẫu và coi ABSTAIN là một hướng.

- **L2 và HAF của biến thể có Macro-F1 cao hơn bản chính** sau hiệu chỉnh Holm, nhưng p = 0,042 là
  sát ngưỡng 0,05. L1 chưa kết luận.
- **Trên validation** hiệu số cùng dấu ở L2 (+0,079) và HAF (+0,099), nhưng sau Holm không nhánh nào
  đạt mức 0,05 (p = 0,110 và 0,060). L1 là −0,021.
- **Cao hơn bản chính không có nghĩa là dự báo được.** Trên cùng các mẫu chung, balanced accuracy của
  biến thể là 0,530 (L2) và 0,489 (HAF), MCC là 0,073 và −0,025, tức vẫn quanh mức đoán ngẫu nhiên.
- **Không tách được nguyên nhân:** hai bản khác cả model lẫn phiên bản runtime (0.40.21 và 0.40.24).
  Chẩn đoán runtime đã đăng ký ở trên chưa chạy, nên chưa biết phần nào của hiệu số đến từ runtime.

### Endpoint của chính biến thể

| Endpoint | Ước lượng | Khoảng 95% | p | Kết luận |
|---|---:|---|---:|---|
| RQ1: D2 trừ L1 | 0,329 | [0,271; 0,388] | < 0,001 | Khác biệt |
| RQ2: HAF trừ L2 | −0,021 | [−0,107; 0,073] | 0,658 | Chưa kết luận |

- **RQ1 trùng với bản chính** vì hai bản dùng cùng bằng chứng và cùng bước truy xuất. Đây không phải
  một lần xác nhận độc lập.
- **RQ2 cho cùng kết luận với bản chính** (−0,011). Trên validation của biến thể HAF hơn L2 0,099,
  khoảng [0,011; 0,158]; ưu thế đó cũng không lặp lại trên test, giống như ở bản chính.
- **RQ3** không được đăng ký cho biến thể.

### Từng nhánh trên tập test

| Nhánh | Trả lời | UP / DOWN / ABSTAIN | Macro-F1 | MCC | Balanced accuracy | Danh mục sau phí |
|---|---:|---|---:|---:|---:|---:|
| Q4 logistic giá (không đổi) | 149 | — | 0,460 | −0,039 | 0,483 | −5,1% |
| L1 RAG có cổng | 149 | 136 / 13 / 0 | 0,399 | −0,013 | 0,496 | −6,8% |
| D2 RAG không cổng (chẩn đoán) | 149 | 149 / 0 / 0 | 0,341 | 0,000 | 0,500 | −6,5% |
| L2 một agent | 145 | 114 / 31 / 4 | 0,496 | 0,076 | 0,531 | −0,1% |
| HAF phân cấp | 139 | 96 / 43 / 10 | 0,458 | −0,054 | 0,475 | −4,1% |

- **So với baseline giá:** L2 có Macro-F1 0,496, cao hơn Q3 (0,483, từ run chính) và Q4 (0,460) về
  con số. Hiệu số này không phải so sánh đã đăng ký và không được kiểm định. HAF thấp hơn cả hai.
- **Danh mục:** không nhánh nào có lãi sau phí. Cùng giai đoạn, VNINDEX tăng 48,4% và mua giữ đều 13
  mã tăng 21,1%.
- **Lệch về UP vẫn còn,** nhẹ hơn ở L2 và HAF. D2 trả UP ở cả 149 mẫu.

### Chỉ số phụ

- **D2 trừ L1 về Macro-F1:** −0,059, khoảng [−0,115; −0,008], p = 0,027, không hiệu chỉnh. Dấu này
  ngược với bản chính (+0,075). Ở biến thể D2 chỉ trả UP, nên con số phản ánh việc đó. Vì vậy dấu
  hiệu "thông tin tương lai làm tăng Macro-F1" của bản chính không lặp lại ở đây.
- **Hiệu chỉnh xác suất:** ECE 0,252 (HAF) và 0,258 (L2); Brier 0,319 và 0,311. Độ tự tin model nêu ra
  vẫn không khớp với tỷ lệ đúng.
- **Trích dẫn:** tỷ lệ trích dẫn hợp lệ 0,886–0,940, thấp hơn bản chính (0,998–1,0). Tỷ lệ lỗi số
  0,078–0,112.
  - **Đính chính 24/12/2026 (tài liệu 74):** chênh lệch này là lỗi định dạng, không phải trích dẫn bịa. Model
    viết `/R2` thay vì `R2` ở 160 nhận định. Đọc lại ID thì trích dẫn hợp lệ là 100% ở cả bốn nhánh, và tỷ
    lệ lỗi số đếm theo tài liệu 73 còn 0,2% (L1, D2), 4,5% (L2) và 4,7% (HAF), thấp hơn bản chính ở từng
    nhánh (3,6%, 4,7%, 8,3% và 9,7%). Số đã khóa ở trên giữ nguyên.
- **Ngưỡng abstention** chọn trên validation của biến thể: D2 và HAF 0; L1 0,70; L2 0,65. Khi áp dụng,
  L1 đạt Macro-F1 0,404 trên 147 mẫu, L2 không đổi.
- **Vận hành:** HAF cần khoảng 5,9 lượt gọi và 135 giây mỗi mẫu (trung vị), L2 2 lượt và 46 giây. Một
  lượt gọi của L2 bị loại khỏi thống kê độ trễ theo quy tắc của bộ đánh giá.

## Khóa test của biến thể

Lệnh `--lock-check` kiểm, `--lock-write` kiểm rồi ghi. Điều kiện:

- Khóa test chính đã tồn tại.
- Chưa có lượt đánh giá niêm phong nào chứa mẫu test, và chưa có phiếu chấm RQ3 nào được xuất.
- Các run validation của biến thể đã niêm phong, không bị ngắt, dùng đúng cấu hình này và bộ
  prompt đã đóng băng, phủ mọi mẫu validation có nhãn, mỗi mẫu đúng một lần.
- Mọi run validation chạy trên cùng một phiên bản Ollama.

File khóa ghi hash cấu hình biến thể, hash cấu hình chính, hash file khóa chính, hash bộ prompt,
hash cấu hình đánh giá, tên và digest model, **phiên bản Ollama** và seal của các run validation.
Runner từ chối chạy tập test khi phiên bản Ollama đang cài khác phiên bản trong khóa.

## Phân tích đã đăng ký

- **Chỉ số của chính biến thể:** cùng bộ đánh giá v1.0 và v1.1, cùng cấu hình đánh giá v1.2.
  Ngưỡng abstention và ngưỡng Q4 được chọn trên các run validation của biến thể.
- **So với thí nghiệm chính:** với từng nhánh L1, L2, HAF, lấy Macro-F1 của biến thể trừ Macro-F1
  của bản chính trên các mẫu cả hai cùng trả lời. Bootstrap 2.000 lần theo khối tháng quyết
  định, seed 20261127, hiệu chỉnh Holm trên ba nhánh. Báo thêm tỷ lệ mẫu hai bản cho cùng hướng.
  Trên tập test, hai bên phải là run của đúng hai cấu hình đã khóa.
- **Vai trò:** đây là phân tích phụ. Endpoint chính vẫn là RQ1–RQ3 của v1.4. Kết quả của cả hai
  bản được báo cáo dù bản nào tốt hơn; không chọn bản tốt hơn làm kết quả chính.
- **RQ3:** không có bộ nhãn người thứ hai. Biến thể chỉ có chỉ số dự báo, RQ1 và RQ2.

## Lệnh

```powershell
.\run.ps1 final-pipeline-instruct --split development --months 2024-05
.\run.ps1 final-pipeline-instruct --replay outputs/final-runs/<run-id>
.\run.ps1 final-pipeline-instruct --lock-check --runs <validation-run-ids>
.\run.ps1 final-pipeline-instruct --lock-write --runs <validation-run-ids>
.\run.ps1 final-pipeline-instruct --evaluate --runs <validation-run-ids>,<test-run-ids>
.\run.ps1 final-pipeline-instruct --compare --main-runs <run-ids> --runs <run-ids>
```

- **Runner:** `final_pipeline_instruct` chạy đúng các bước của pipeline v1.0 với cấu hình của
  biến thể, qua cùng adapter Ollama và cùng thiết lập với bản chính. Code pipeline, bằng chứng
  và prompt đã ghim không bị sửa.
- **Server:** các run từ ngày 20/12/2026 thêm `--ollama-url http://127.0.0.1:11435` vào lệnh
  chạy, để gọi bản Ollama 0.40.24 cố định.
- **Lưu run:** run nằm trong `final-runs`, có hash cấu hình riêng nên không lẫn với run chính.
  Mỗi lược đồ cấu hình từ chối cấu hình của bên kia, nên replay phải dùng lệnh của biến thể.
- **Phần suy luận:** mỗi run ghi số phản hồi có phần suy luận vào `variant.json`. Với model
  Instruct, con số mong đợi là 0.

## Giới hạn

- Hai model là hai bộ trọng số khác nhau của cùng một họ. Khác biệt về kết quả không quy được
  riêng cho việc "được huấn luyện để suy luận hay không".
- Biến thể ra đời sau khi thấy kết quả validation của v1.4, nên nó là thí nghiệm bổ sung có
  đăng ký trước, không phải một phần của protocol gốc.
- Khóa chính không ghim phiên bản Ollama; mọi run chính đều tự ghi phiên bản. Khóa của biến thể
  thì ghim.
- Một họ model, một máy. Kết quả không nói gì về model lớn hơn hay runtime khác.
- **Ghi chú 24/12/2026 (tài liệu 77):** mọi câu trả lời của bản Instruct được viết với các khóa
  theo thứ tự bảng chữ cái, không theo thứ tự của lược đồ như model chính. Một quyết định vì thế bắt
  đầu bằng `abstain_reason` và viết `summary` sau `direction`. So sánh hai model ở tài liệu này
  gộp cả khác biệt đó; các số đã ghi không đổi.
- **Ghi chú 26/12/2026 ([tài liệu 78](78-rerun-noise.md)):** mức dao động khi chỉ chạy lại trên cùng bản Ollama
  0.40.24 là nhỏ ở cả hai model. Ở bản chính, 23/24 hướng HAF giống nhau; ở bản Instruct, cả 52 hướng cuối của một
  tháng validation giống nhau. Khác biệt giữa hai bản Ollama ở model chính thì không nhỏ: trên 29 mẫu validation có
  dòng báo cáo tài chính, 8 hướng HAF khác nhau giữa run đã khóa trên 0.40.21 và lượt chạy lại trên 0.40.24. So sánh
  hai model ở tài liệu này vì thế có thể mang một phần từ môi trường chạy; chẩn đoán runtime đã đăng ký vẫn chưa chạy.
  Các số đã ghi không đổi.
