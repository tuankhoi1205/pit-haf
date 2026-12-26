# 70. Cải tiến v2: lời nhắc xét hai phía cho nhánh một agent (thăm dò)

## Tính chất của thí nghiệm

- **Đây là thí nghiệm thăm dò.** Nó được thiết kế ngày 23/12/2026, sau khi kết quả test của bản
  chính (tài liệu 64) và của bản Instruct (tài liệu 66) đã được đọc. Kết quả của nó, kể cả trên
  12 tháng test của năm 2025, **không thay được kết quả đã khóa** của RQ1, RQ2, RQ3.
- Nó làm theo đề xuất P2 ở tài liệu 69, do người làm khóa luận yêu cầu ("tiếp tục cải tiến").

## Thay đổi gì, giữ nguyên gì

- **Chỉ đổi hai lời nhắc của nhánh L2** (bước phân tích và bước quyết định), trong
  `src/pit_haf/research/final_prompts_v2.py`:
  - Bước phân tích phải nêu điểm mạnh nhất cho phía giảm và cho phía tăng, mỗi điểm trích ID.
    Lời nhắc nói rõ giọng tích cực chung chung của báo cáo thường niên, kế hoạch hay mục tiêu
    chưa thực hiện không phải là dấu hiệu giá tăng trong 5 phiên.
  - Bước quyết định so sánh hai điểm đó. Lời nhắc nói rõ trong 5 phiên giá tăng hay giảm có khả
    năng gần ngang nhau, nên doanh nghiệp kinh doanh tốt không phải lý do đủ để chọn UP.
  - Cả hai bước trả lời ngắn hơn: tối đa 2 nhận định, mỗi nhận định tối đa 120 ký tự.
- **Giữ nguyên mọi thứ khác** của bản Instruct: model Qwen3-4B-Instruct-2507, bản Ollama 0.40.24
  cố định, bằng chứng, truy xuất, cổng thời gian, thiết lập model và lược đồ đầu ra.
  `configs/final_pipeline_v2_0.json` chỉ khác cấu hình Instruct ở danh sách nhánh (chỉ L2) và tên
  bộ lời nhắc; bộ chạy kiểm tra điều này trước mỗi lượt.
- **Vì vậy so sánh với bản Instruct trên cùng mẫu tách riêng được tác dụng của lời nhắc:** cùng
  model, cùng runtime, cùng bằng chứng, chỉ khác hai lời nhắc.
- File lời nhắc đã ghim (`final_prompts.py`) không bị sửa. Bộ chạy chỉ thay hai lời nhắc trong
  lúc chạy rồi trả lại như cũ.

## Lý do

- Mọi nhánh LLM nói UP nhiều hơn hẳn tỉ lệ nhãn UP, ở cả hai model và trên cả ba tập (tài liệu
  68).
- Giả thuyết (chưa đo): báo cáo thường niên và tin doanh nghiệp viết giọng tích cực, và model coi
  giọng đó là lý do chọn UP. Nếu đúng, buộc model nêu cả phía giảm sẽ làm giảm độ lệch.

## Lịch sử trên tập phát triển

- **v2.0:** tháng 9/2023 bị dừng tay sau 16 lượt gọi, vì 3 lượt vượt giới hạn 512 token đầu ra:
  phần tóm tắt hai phía cộng ba nhận định dài không vừa. Run `20261223T061908Z-b2890103` chưa niêm
  phong và được giữ lại.
- **v2.1:** giữ nguyên nội dung, chỉ yêu cầu trả lời ngắn hơn. Chạy ba tháng phát triển như pilot
  của bản Instruct (9/2023, 1/2024, 5/2024). 78 lượt gọi đều đúng lược đồ, dài nhất 236 token.

| Trên 39 mẫu phát triển | Bản Instruct | v2.1 |
|---|---:|---:|
| Trả lời | 36 | 37 |
| Tỉ lệ dự đoán UP | 69% | 62% |
| Macro-F1 | 0,518 | 0,639 |
| MCC | 0,051 | 0,287 |
| Balanced accuracy | 0,524 | 0,640 |

Nhãn UP chiếm 56% trên tập này. Ba tháng là quá ít để kết luận (khoảng tin cậy theo khối tháng
chứa 0), nên đây chỉ là kiểm tra định dạng và hướng đi.

## Quy tắc đặt trước khi xem validation

Viết và commit trước khi đọc bất kỳ kết quả validation nào của v2.1:

1. Chạy đủ 6 tháng validation (7–12/2024), mỗi tháng một run, cùng runtime.
2. **Không sửa lời nhắc sau khi xem validation.** Dù v2.1 tốt hơn hay kém hơn bản Instruct trên
   validation, khóa `configs/final_test_lock_v2_0.json` vẫn được ghi từ 6 run đó.
3. Chạy 12 tháng test đúng một lần dưới khóa đó. Một tháng bị máy làm gián đoạn được chạy lại theo
   quy tắc ở tài liệu 66.
4. Báo cáo cả validation và test: hiệu số Macro-F1 và balanced accuracy của v2.1 trừ bản Instruct
   trên mẫu cả hai cùng trả lời, bootstrap 2.000 lần theo khối tháng, seed 20261127; kèm MCC, độ
   phủ và tỉ lệ dự đoán UP của từng bên. Không hiệu chỉnh cho nhiều phép so sánh, vì đây là thăm
   dò.
5. Kết quả test được báo cạnh kết quả đã khóa, ghi rõ là thăm dò.

## Validation (7–12/2024) và khóa

- **Chạy:** 6 run, 152 lượt gọi, tất cả đúng lược đồ, cùng Ollama 0.40.24 cố định, replay khớp.
- **So với bản Instruct trên 76 mẫu validation** (nhãn UP chỉ chiếm 22% trên tập này):

| | Bản Instruct | v2.1 |
|---|---:|---:|
| Trả lời | 73 | 71 |
| Tỉ lệ dự đoán UP | 84% | 73% |
| Macro-F1 | 0,272 | 0,351 |
| MCC | −0,122 | −0,055 |
| Balanced accuracy | 0,445 | 0,471 |
| Trích dẫn hợp lệ | 94,7% | 100% |

- **Hiệu số v2.1 trừ Instruct** trên mẫu cả hai cùng trả lời: Macro-F1 +0,063, khoảng
  [−0,046; 0,139], p = 0,199; balanced accuracy +0,014, khoảng [−0,099; 0,086], p = 0,788. Cả hai
  chưa kết luận.
- **Đọc kết quả:** lời nhắc mới làm giảm tỉ lệ dự đoán UP, nhưng vẫn cao hơn nhiều so với tỉ lệ
  nhãn UP. Balanced accuracy vẫn gần 0,5, nên trên validation chưa thấy khả năng dự báo tăng
  thêm. Mức tăng Macro-F1 chủ yếu đến từ việc nói DOWN nhiều hơn trên một tập mà phần lớn nhãn là
  DOWN.
- **Khóa:** đúng quy tắc 2, khóa `configs/final_test_lock_v2_0.json` được ghi từ 6 run này lúc
  07:49 UTC ngày 23/12/2026 mà không sửa gì. So sánh: `20261223T074801Z-0b01b056`.

## Test (1–12/2025), thăm dò

Kết quả này là thăm dò (quy tắc 5). Nó không thay kết quả đã khóa của bản chính (tài liệu 64)
hay của bản Instruct (tài liệu 66).

- **Chạy:** đúng một lần dưới khóa `configs/final_test_lock_v2_0.json`, 12 run (mỗi tháng một
  run), 298 lượt gọi, tất cả đúng lược đồ, không tháng nào bị gián đoạn, replay đều khớp. Cùng
  Ollama 0.40.24 cố định với bản Instruct.
- **So với bản Instruct trên 149 mẫu test** (nhãn UP chiếm 52%):

| | Bản Instruct | v2.1 |
|---|---:|---:|
| Trả lời | 145 | 146 |
| Tỉ lệ dự đoán UP | 79% | 77% |
| Macro-F1 | 0,496 | 0,482 |
| MCC | 0,076 | 0,040 |
| Balanced accuracy | 0,531 | 0,517 |
| Số nhận định | 447 | 298 |
| Trích dẫn hợp lệ | 94,0% | 100% |
| Tỉ lệ nhận định sai số liệu (cách cũ; cách sửa ở tài liệu 73 cho 9,4% và 2,7%) | 11,2% | 4,4% |

- **Hiệu số v2.1 trừ Instruct** trên mẫu cả hai cùng trả lời, bootstrap 2.000 lần theo 12 khối
  tháng: Macro-F1 −0,021, khoảng [−0,086; 0,048], p = 0,569; balanced accuracy −0,021, khoảng
  [−0,075; 0,041], p = 0,499. Cả hai chưa kết luận. Hai bên cùng hướng trên 80% số mẫu.
- **Đọc kết quả:**
  - Trên test, lời nhắc xét hai phía gần như không làm giảm độ lệch về UP (79% còn 77%, so với
    52% nhãn UP). Mức giảm thấy trên validation không lặp lại.
  - Khả năng dự báo không tăng: balanced accuracy vẫn quanh 0,5 và hiệu số còn hơi âm.
  - Trích dẫn hợp lệ và tỉ lệ sai số liệu tốt hơn, nhưng chưa được kiểm định. Một phần có thể
    chỉ vì v2.1 viết ít nhận định hơn và ngắn hơn (tối đa 2 thay vì 3, mỗi nhận định tối đa 120
    ký tự).
  - **Đính chính 24/12/2026 (tài liệu 74):** v2.1 chỉ hơn ở chỗ viết đúng dạng ID. Đọc lại các ID viết sai
    dạng như `/R2` thì bản Instruct cũng có 100% trích dẫn hợp lệ, và tỉ lệ sai số liệu là 4,5% so với 2,7%
    của v2.1.
- **Kết luận:** giả thuyết "giọng tích cực của báo cáo làm model chọn UP, và buộc xét cả phía giảm
  sẽ sửa được" không được ủng hộ ở mức lời nhắc. Không dùng v2.1 thay bản Instruct.
- **Ghi chú 24/12/2026 (tài liệu 77):** ở cả hai phía của so sánh này, model viết các khóa theo
  thứ tự bảng chữ cái, nên `summary` luôn được viết sau `direction` dù lời nhắc dặn viết trước. Giả
  thuyết ở trên vì thế chưa được thử trong điều kiện model lập luận xong rồi mới chọn hướng.
- **Ghi chú 26/12/2026 ([tài liệu 78](78-rerun-noise.md)):** hai phía của so sánh này chạy trên cùng bản Ollama
  0.40.24. Mức dao động khi chỉ chạy lại trên bản này là nhỏ: ở một tháng validation của bản Instruct, 125/126 câu
  trả lời và cả 52 hướng cuối (13 mẫu, bốn nhánh) giống nhau. Chạy lại vì thế không phải là nguồn dao động đáng kể
  của so sánh này. Phép đo chỉ có một tháng và không chạy trên test.
- So sánh: `20261223T093308Z-7fb864e8`.

## Lệnh

```powershell
.\run.ps1 final-pipeline-v2 --split validation --months 2024-07 --ollama-url http://127.0.0.1:11435
.\run.ps1 final-pipeline-v2 --replay <run-folder>
.\run.ps1 final-pipeline-v2 --lock-check --runs <6 run validation>
.\run.ps1 final-pipeline-v2 --lock-write --runs <6 run validation>
.\run.ps1 final-pipeline-v2 --compare --base-runs <run Instruct cùng mẫu> --runs <run v2>
```
