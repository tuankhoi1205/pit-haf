# 77. Thứ tự viết các trường trong câu trả lời của bản Instruct (thăm dò)

## Tính chất

- **Thăm dò.** Thí nghiệm được thiết kế sau khi đã đọc kết quả test 2025. Nó không chạy trên tập
  test và không thay kết quả nào đã khóa.
- **Quy tắc đặt trước khi gọi model:** tài liệu này, cấu hình `configs/final_field_order_v1_0.json`
  và mô-đun `final_field_order.py` được commit trước lượt gọi model đầu tiên của thí nghiệm.

## Điều đã thấy (không cần nhãn)

Bộ lời nhắc v1.4 xếp phần lập luận trước phần kết luận trong mọi câu trả lời và dựa vào việc model
viết các trường đúng theo thứ tự của lược đồ. Lý do được ghi trong `final_prompts.py` từ bản v1.3:
ở bản v1.2, các nhánh phân cấp trả lời DOWN ở 146–151 trong 154 mẫu, và một trong hai nguyên nhân
được nêu là kết luận khi đó là thứ model viết đầu tiên.

Đếm từ chính văn bản model trả về trong các lượt chạy đã lưu (số câu viết đúng thứ tự thiết kế
trên tổng số câu):

| Model và phiên bản Ollama | Decision | Findings | Risk |
|---|---:|---:|---:|
| Model chính, 0.40.21 (validation và test) | 1243/1243 | 964/964 | 350/350 |
| Model chính, 0.40.24 (ba lượt chạy lại của tài liệu 75) | 15/15 | 42/42 | 15/15 |
| Bản Instruct, 0.40.24 (validation và test) | 0/893 | 0/868 | 0/225 |
| Bản Instruct với lời nhắc v2 (tài liệu 70) | 0/225 | 0/225 | – |

Bản Instruct luôn viết các khóa của mỗi đối tượng theo thứ tự bảng chữ cái:

| Lược đồ | Thứ tự thiết kế | Thứ tự bản Instruct đã viết |
|---|---|---|
| Decision | claims → summary → direction → confidence → abstain_reason | abstain_reason → claims → confidence → direction → summary |
| Findings | claims → summary → stance | claims → stance → summary |
| Risk | risks → conflicts → level | conflicts → level → risks |
| Claim | text → evidence | evidence → text |

- **Không phải do phiên bản Ollama:** model chính chạy trên cùng bản 0.40.24 vẫn viết đúng thứ tự.
- **Nguyên nhân khớp với một lỗi đã được báo của Ollama.** Issue
  [ollama/ollama#18717](https://github.com/ollama/ollama/issues/18717) (đọc ngày 24/12/2026, đang
  mở; bản sửa đề xuất ở PR #18721 chưa được gộp) mô tả: khi một model đi theo đường chat gốc của
  llama-server thay vì mẫu hội thoại do Ollama tự dựng, Ollama giải mã lược đồ rồi mã hóa lại, và
  bước đó xếp các khóa theo bảng chữ cái. Nhật ký máy chủ của dự án khớp với mô tả này: model chính
  được khởi động với `--no-jinja --chat-template chatml`, bản Instruct thì không. Mã nguồn Ollama
  0.40.24 chưa được đọc để xác minh trực tiếp.
- **Cách né được nêu trong chính issue đó** là đặt tên khóa sao cho thứ tự bảng chữ cái trùng thứ
  tự mong muốn. Bản sửa ở dưới dùng đúng cách này.
- **Dấu vết trong câu trả lời:** bản Instruct viết `abstain_reason` đầu tiên và ghi `none` ở 890
  trong 900 quyết định. Trong 28 lần nó chọn ABSTAIN, 18 lần lý do vẫn là `none`. Model chính viết
  trường này sau cùng: cả 106 lần ABSTAIN đều có lý do.
- **Tóm tắt nói ngược với quyết định** (đếm thêm ngày 24/12/2026 trước lượt gọi model đầu tiên,
  bằng cách dò cụm từ, không dùng nhãn): trong các quyết định UP hoặc DOWN của bản Instruct, phần
  `summary`, vốn được viết sau `direction`, nói rằng không có hoặc không đủ bằng chứng, hay xu
  hướng chưa rõ, ở 76/218 câu của L2 (35%) và 33/205 câu của HAF (16%). Ở model chính, nơi
  `summary` được viết trước `direction`, con số là 7/222 và 0/195. Lời nhắc dặn chọn ABSTAIN khi
  bằng chứng không nghiêng rõ. Phép đếm dò cụm từ nên chỉ là ước lượng thô.

## Ảnh hưởng tới các tài liệu trước

- Mọi câu trả lời của bản Instruct ở các tài liệu 66, 70, 73, 74 và 75 đều được viết theo thứ tự
  bảng chữ cái. Các số đã ghi vẫn đúng là số đo được.
- So sánh model chính với bản Instruct ở tài liệu 66 vì thế gộp hai khác biệt: model và thứ tự
  viết các trường.
- Lời nhắc (kể cả bản v2) dặn "viết claims và summary trước, rồi mới chọn direction", nhưng ở bản
  Instruct phần summary luôn được viết sau direction.

## Bản sửa

- **Đổi tên khóa cấp trên của ba lược đồ** bằng một tiền tố chữ cái, để thứ tự bảng chữ cái trùng
  thứ tự thiết kế: `a_claims, b_summary, c_direction, d_confidence, e_abstain_reason`;
  `a_claims, b_summary, c_stance`; `a_risks, b_conflicts, c_level`.
- **Câu "Trả JSON: …" ở cuối mỗi lời nhắc gọi đúng tên khóa mới.** Mọi câu khác, model, thiết lập,
  bằng chứng, truy xuất và bốn nhánh (L1, D2, L2, HAF) giữ nguyên của bản Instruct.
- **Không đổi Claim và Verdict.** Claim vẫn là evidence → text như bản Instruct đã viết, để thí
  nghiệm chỉ đo một thay đổi: kết luận được viết sau lập luận. Verdict vốn đã đúng thứ tự.
- **Pipeline không đổi:** lớp `Restoring` gửi lược đồ đã đổi tên, lưu nguyên phản hồi của model và
  trả câu trả lời về tên khóa cũ cho các bước sau.

## Quy tắc đặt trước

1. **Kiểm tra cơ học trên development, không đọc nhãn:** chạy bốn mẫu đầu của tháng 05/2024. Chỉ
   chạy tiếp validation khi mọi câu Decision, Findings và Risk được viết đúng thứ tự thiết kế, và
   số lượt gọi không hợp lệ lược đồ không nhiều hơn bản Instruct trên cùng bốn mẫu quá một lượt.
   Không đạt thì dừng và ghi lại.
2. **Validation:** 76 mẫu của sáu tháng 07–12/2024, bốn nhánh, cùng máy chủ Ollama 0.40.24. Phía
   đối chứng là các lượt chạy Instruct đã lưu trên đúng các mẫu này.
3. **Chỉ số, tính cho từng nhánh; hai nhánh chính là L2 và HAF:**
   - quyết định có đổi không: tỉ lệ UP trong số câu đã trả lời, tỉ lệ trả lời, tỉ lệ mẫu hai phía
     cùng hướng;
   - dự báo có tốt hơn không: balanced accuracy và Macro-F1 trên các mẫu cả hai phía cùng trả lời;
   - khoảng tin cậy 95% bằng bootstrap theo khối tháng (2.000 lần, seed 20261127); hiệu chỉnh Holm
     trên bốn phép thử "quyết định có đổi" (hai nhánh chính × tỉ lệ UP và tỉ lệ trả lời).
4. **Cách đọc:**
   - "Thứ tự viết làm đổi quyết định" chỉ khi ít nhất một trong bốn phép thử có p sau Holm dưới
     0,05.
   - "Dự báo tốt hơn" chỉ khi khoảng tin cậy của hiệu balanced accuracy ở HAF nằm hoàn toàn trên 0.
   - Mọi trường hợp khác ghi là "không thấy khác biệt" và không gọi là cải tiến.
5. **Không chạy test trong thí nghiệm này,** dù kết quả thế nào. Mô-đun từ chối tập test.
6. **Mỗi tháng chạy một lần.** Chạy lại vì lỗi máy là một lượt mới có ghi lý do; mọi lượt đều giữ.

## Giới hạn biết trước

- Nhãn validation đã được đọc ở nhiều tài liệu trước, và chỉ có 76 mẫu trong sáu tháng, nên khoảng
  tin cậy sẽ rộng.
- Đổi tên khóa là cách duy nhất tìm được để đổi thứ tự viết, nên hai thay đổi này không tách được
  khỏi nhau.
- Thứ tự bên trong Claim không được sửa.

## Kết quả

Mục này được viết sau khi quy tắc đã commit.

### Bước 1, kiểm tra trên development: đạt

- Trên bốn mẫu đầu của tháng 5/2024, cả 16 quyết định, 16 bản phân tích và 4 đánh giá rủi ro đều được viết đúng thứ tự
  thiết kế (lập luận trước, kết luận sau).
- Không lượt gọi nào trong 40 lượt sai lược đồ. Bản Instruct gốc trên cùng bốn mẫu cũng không có lượt nào.
- Run `20261224T144053Z-3a6a62c2`, so với run gốc `20261220T035332Z-789624f5`.

### Bước 2, validation

Chưa có kết quả.
