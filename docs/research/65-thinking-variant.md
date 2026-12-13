# 65 — Biến thể có suy luận: thí nghiệm đăng ký thứ hai

Ngày 13/12/2026. Tài liệu này đăng ký một thí nghiệm thứ hai chạy cạnh thí nghiệm chính v1.4.
Nó được viết trước khi có lượt đánh giá nào đọc đầu ra của tập test. Thí nghiệm chính không
đổi: [khóa test](64-final-evaluation.md) ghi ngày 11/12/2026 vẫn nguyên, và kết quả của nó vẫn
là kết quả chính của khóa luận.

## Vì sao có biến thể này

Model đã ghim là Qwen3-4B-Thinking-2507. Pipeline chính gọi nó với `think: false` và một lược đồ
JSON, nên model viết JSON ngay từ token đầu và không có bước suy luận nào (đã kiểm trên 413 lượt
gọi, xem [tài liệu 63](63-final-pipeline.md)). Tức là model đang được dùng khác chế độ mà nó được
huấn luyện.

Biến thể đổi đúng một điều: bật suy luận. Câu hỏi của nó là "cùng pipeline, cùng prompt, cùng
bằng chứng, model có dự báo khác đi khi được suy luận trước khi trả lời không".

## Những gì đã biết và chưa biết lúc đăng ký

| Đã xem | Chưa xem |
|---|---|
| Kết quả tập phát triển và validation của v1.4: các nhánh LLM gần như luôn trả UP, Macro-F1 0,18–0,28, thấp hơn baseline momentum 0,50 | Mọi hướng dự báo, nhãn và chỉ số của tập test |
| Số lượt gọi, trạng thái lược đồ và thời điểm của các run test đang chạy | Nội dung phản hồi của các run test |

Biến thể được thiết kế sau khi thấy kết quả validation của v1.4, và chính kết quả đó là lý do có
nó. Nó không được thiết kế sau khi thấy tập test. Lệnh khóa của biến thể từ chối ghi khi đã có
một lượt đánh giá niêm phong chứa mẫu test, hoặc khi phiếu chấm RQ3 đã được xuất từ run test.

## Cấu hình

`configs/final_pipeline_thinking_v1_0.json` chỉ được khác cấu hình chính ở các trường sau. Runner
kiểm điều đó trước mỗi lần chạy.

| Trường | Chính v1.4 | Biến thể |
|---|---|---|
| `model.think` | `false` | `true` |
| `model.num_predict` | 512 | 4096 |
| `model.num_ctx` | 4096 | 8192 |
| `model.timeout_seconds` | 300 | 600 |
| `arms` | 8 nhánh | L1, D2, L2, HAF |

- **Giữ nguyên:** bộ prompt v1.4, lược đồ đầu ra, cổng thời gian, truy xuất, công cụ dòng BCTC,
  digest model, seed 42, temperature 0, không thử lại.
- **Vì sao đổi ba trường kia:** phần suy luận tốn token đầu ra, nên cần ngân sách đầu ra và cửa
  sổ ngữ cảnh lớn hơn, và mỗi lượt gọi lâu hơn.
- **Bốn nhánh:** đủ cho RQ1 (D2 so với L1) và RQ2 (HAF so với L2). Các ablation A5, A7 và nhánh
  L0 không chạy lại.

## Thứ tự và điều kiện dừng

1. **Thử runtime trên một mẫu phát triển.** Kiểm Ollama có trả phần suy luận khi `think: true` đi
   cùng lược đồ JSON hay không. Mỗi run ghi số phản hồi có phần suy luận vào `variant.json`.
2. **Chạy thử trên tập phát triển** với 39 mẫu của các tháng 9/2023, 1/2024 và 5/2024, là các
   tháng đã dùng cho pilot v1.4.
3. **Điều kiện dừng sau bước 1 và 2:** dừng biến thể nếu dưới 90% lượt gọi đúng lược đồ, hoặc
   nếu dưới một nửa số phản hồi có phần suy luận. Khi dừng, lý do được ghi vào tài liệu này và
   thí nghiệm chính không bị ảnh hưởng.
4. **Chỉnh sau bước 2:** chỉ được đổi `num_predict` (1024–4096) và `timeout_seconds`. Cấu hình đổi
   thì hash đổi; giá trị cuối được ghi vào tài liệu này trước khi chạy validation. Prompt không
   đổi.
5. **Validation:** 6 tháng 7–12/2024, 76 mẫu có nhãn, trên cùng một phiên bản Ollama.
6. **Khóa riêng:** `configs/final_test_lock_thinking_v1_0.json`, ghi một lần và không ghi đè.
7. **Sau khi có khóa riêng** mới đánh giá tập test của thí nghiệm chính, rồi chạy tập test của
   biến thể.

## Khóa test của biến thể

Lệnh `--lock-check` kiểm, `--lock-write` kiểm rồi ghi. Điều kiện:

- Khóa test chính đã tồn tại.
- Chưa có lượt đánh giá niêm phong nào chứa mẫu test, và chưa có phiếu chấm RQ3 nào được xuất.
- Các run validation của biến thể đã niêm phong, không bị ngắt, dùng đúng cấu hình này và bộ
  prompt đã đóng băng, phủ mọi mẫu validation có nhãn, mỗi mẫu đúng một lần.
- Mọi run validation chạy trên cùng một phiên bản Ollama.

File khóa ghi hash cấu hình biến thể, hash cấu hình chính, hash file khóa chính, hash bộ prompt,
hash cấu hình đánh giá, digest model, **phiên bản Ollama** và seal của các run validation. Runner
từ chối chạy tập test khi phiên bản Ollama đang cài khác phiên bản trong khóa.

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
.\run.ps1 final-pipeline-thinking --split development --months 2024-05
.\run.ps1 final-pipeline-thinking --replay outputs/final-runs/<run-id>
.\run.ps1 final-pipeline-thinking --lock-check --runs <validation-run-ids>
.\run.ps1 final-pipeline-thinking --lock-write --runs <validation-run-ids>
.\run.ps1 final-pipeline-thinking --evaluate --runs <validation-run-ids>,<test-run-ids>
.\run.ps1 final-pipeline-thinking --compare --main-runs <run-ids> --runs <run-ids>
```

- **Runner:** `final_pipeline_thinking` chạy đúng các bước của pipeline v1.0 với cấu hình của
  biến thể. Code pipeline, bằng chứng và prompt đã ghim không bị sửa.
- **Lưu run:** run nằm trong `final-runs`, có hash cấu hình riêng nên không lẫn với run chính.
  Mỗi lược đồ cấu hình từ chối cấu hình của bên kia, nên replay phải dùng lệnh của biến thể.
- **Phần suy luận:** được lưu nguyên văn trong phản hồi thô của từng lượt gọi. Pipeline chỉ dùng
  phần JSON trả lời.

## Thay đổi ở bộ đánh giá

Để đọc được run của biến thể, ba module đánh giá được sửa nhỏ, khi chưa có đầu ra test nào được
đọc:

- `final_evaluation` và `final_evaluation_v11` đọc panel giá của run từ JSON cấu hình, thay vì
  kiểm cả cấu hình theo lược đồ của pipeline chính.
- `final_evaluation_v11` nhận tên file khóa để kiểm; mặc định vẫn là khóa chính. Manifest của
  lượt đánh giá ghi thêm hash file khóa đã dùng.
- `final_test_lock` đọc danh sách nhánh của run từ JSON cấu hình.

Kiểm hồi quy: chạy lại đánh giá validation v1.4 cho đúng hash kết quả cũ `5ea8e476…`
(`20261211T065403Z-4d1970b8` và `20261213T034013Z-1cb1bd62`). Tính lại lượt đánh giá v1.0 trên tập
phát triển `20261129T175420Z-50b13c78` cũng cho đúng hash cũ.

## Giới hạn

- Biến thể đổi cùng lúc cờ suy luận, cửa sổ ngữ cảnh và ngân sách đầu ra. Không tách được ảnh
  hưởng riêng của từng thứ.
- Biến thể ra đời sau khi thấy kết quả validation của v1.4, nên nó là thí nghiệm bổ sung có
  đăng ký trước, không phải một phần của protocol gốc.
- Khóa chính không ghim phiên bản Ollama; mọi run chính đều tự ghi phiên bản. Khóa của biến thể
  thì ghim.
- Một model, một máy. Kết quả không nói gì về model lớn hơn hay runtime khác.
