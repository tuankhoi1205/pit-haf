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

### Bước 2, validation: thứ tự viết làm đổi quyết định, dự báo không tốt hơn

**Kết luận theo quy tắc 4**

- **"Thứ tự viết làm đổi quyết định": có.** Ba trong bốn phép thử có p sau Holm dưới 0,05.
- **"Dự báo tốt hơn": không.** Hiệu balanced accuracy của HAF là −0,052, khoảng tin cậy 95% từ
  −0,074 đến −0,019, nằm hoàn toàn dưới 0.
- Bản sửa không được gọi là cải tiến, không được đưa vào HAF và không chạy trên tập test.

**Lượt chạy**

- 76 mẫu của sáu tháng 07–12/2024, bốn nhánh, máy chủ Ollama 0.40.24 ở cả hai phía.
- Kiểm tra cơ học: phía bản sửa viết đúng thứ tự thiết kế ở 298/298 quyết định, 287/287 bản phân
  tích và 76/76 đánh giá rủi ro; phía đối chứng là 0 ở cả ba. Cả 737 lượt gọi của mỗi phía đều hợp
  lệ lược đồ.
- Tháng 07/2024 được chạy hai lần. Lượt đầu (`20261224T145917Z-7ea68655`) bị dừng ngày 24/12/2026
  vì máy chạy bằng pin rồi tắt; lượt này chưa niêm phong, được giữ lại và không dùng. Lượt dùng là
  lượt chạy lại ngày 25/12/2026 (quy tắc 6).
- Phép so sánh đã niêm phong: `outputs/final-field-order-comparisons/20261225T082014Z-5898cc73`.
  Một bản đếm lại độc lập từ các tệp mẫu và tệp lượt gọi cho cùng các số ở bảng dưới.

**Số mẫu có trả lời và tỉ lệ UP**

| Nhánh | Có trả lời: đối chứng → bản sửa | UP trong số có trả lời | Cùng hướng ở hai phía |
|---|---:|---:|---:|
| L1 | 75/76 → 56/76 | 69/75 → 55/56 | 56/76 |
| D2 | 76/76 → 60/76 | 76/76 → 60/60 | 60/76 |
| L2 | 73/76 → 60/76 | 61/73 → 51/60 | 55/76 |
| HAF | 66/76 → 39/76 | 56/66 → 37/39 | 42/76 |

**Bốn phép thử đã đăng ký** (bản sửa trừ đối chứng, bootstrap theo sáu khối tháng)

| Phép thử | Hiệu | Khoảng tin cậy 95% | p sau Holm |
|---|---:|---:|---:|
| HAF, tỉ lệ trả lời | −35,5 điểm | −46,7 đến −23,4 | 0,000 |
| L2, tỉ lệ trả lời | −17,1 điểm | −23,4 đến −10,8 | 0,000 |
| HAF, tỉ lệ UP | +10,0 điểm | +1,5 đến +19,7 | 0,028 |
| L2, tỉ lệ UP | +1,4 điểm | −7,9 đến +9,9 | 0,735 |

- p = 0,000 nghĩa là không lần nào trong 2.000 lần lấy mẫu lại cho hiệu từ 0 trở lên. Với sáu khối
  tháng, điều này chỉ nói rằng tỉ lệ trả lời giảm ở cả sáu tháng.
- Tỉ lệ trả lời giảm ở cả 24 ô nhánh × tháng.

**Dự báo trên các mẫu cả hai phía cùng trả lời**

| Nhánh | Số mẫu (nhãn UP) | Balanced accuracy: đối chứng → bản sửa | Hiệu, khoảng tin cậy 95% |
|---|---:|---:|---:|
| L1 | 56 (13) | 0,473 → 0,512 | +0,038 (0,000 đến +0,071) |
| D2 | 60 (13) | 0,500 → 0,500 | 0,000 |
| L2 | 58 (12) | 0,429 → 0,482 | +0,053 (0,000 đến +0,198) |
| HAF | 38 (9) | 0,586 → 0,534 | −0,052 (−0,074 đến −0,019) |

- Mỗi ô chỉ có 9–13 mẫu nhãn UP, nên các hiệu này dễ dao động. Khoảng tin cậy của HAF nằm dưới 0
  nhưng dựa trên 38 mẫu; nó đủ để bác "dự báo tốt hơn", chưa đủ để nói chắc là kém hơn.
- Trên toàn bộ mẫu mỗi phía tự trả lời, balanced accuracy của HAF là 0,555 (66 mẫu) và 0,534
  (39 mẫu).
- Trả lời ít hơn không làm phần còn lại đúng hơn: accuracy của HAF trên các mẫu có trả lời là 0,348
  ở đối chứng và 0,308 ở bản sửa.

**Quyết định đổi như thế nào**

- **Phần lớn thay đổi là từ UP sang ABSTAIN.** Ở HAF: 23 mẫu UP → ABSTAIN, 5 mẫu DOWN → ABSTAIN,
  4 mẫu DOWN → UP, 1 mẫu UP → DOWN và 1 mẫu ABSTAIN → UP. Ở D2, cả 16 thay đổi là UP → ABSTAIN.
- **Câu trả lời DOWN gần như biến mất ở HAF và L1:** HAF từ 10 xuống 2, L1 từ 6 xuống 1, L2 từ 12
  xuống 9. Tỉ lệ UP của HAF tăng vì vậy, không phải vì có thêm câu UP.
- **Mọi lần ABSTAIN của bản sửa đều có lý do.** Ở HAF, cả 37 lần ghi `unresolved_conflict`. Phía
  đối chứng ghi `none` ở 4/10 lần ABSTAIN của HAF và 3/3 lần của L2.
- **Các bước trước quyết định của HAF đổi ít hơn nhiều.** Nhận định của chuyên gia: positive
  125 → 131, negative 15 → 9, neutral 71 → 69, insufficient 17 → 19. Mức rủi ro: elevated 47 → 57,
  normal 27 → 17.

**Đếm thêm sau khi thấy kết quả, không dùng nhãn** (dò cụm từ như ở mục "Điều đã thấy", chỉ là ước
lượng thô): số quyết định UP hoặc DOWN mà phần `summary` nói không có hoặc không đủ bằng chứng.

| Nhánh | Đối chứng | Bản sửa |
|---|---:|---:|
| L1 | 3/75 | 2/56 |
| D2 | 1/76 | 2/60 |
| L2 | 29/73 (40%) | 5/60 (8%) |
| HAF | 12/66 (18%) | 9/39 (23%) |

- Ở L2, khi tóm tắt được viết trước, model phần lớn không còn vừa nói thiếu bằng chứng vừa chọn một
  hướng. Ở HAF, con số này không giảm.

**Giới hạn của kết quả**

- **Chưa tách được khỏi nhiễu chạy lại.** Một lần chạy lại không sửa gì đã làm đổi 8/29 hướng ở
  model chính (tài liệu 75). Mức nhiễu này ở bản Instruct chưa được đo; tài liệu 78 sẽ đo. Phép thử
  bootstrap ở trên không tính tới nó. Tỉ lệ trả lời giảm đều ở mọi nhánh và mọi tháng nên khó là do
  nhiễu, còn các thay đổi nhỏ hơn (tỉ lệ UP của HAF, hiệu balanced accuracy) thì có thể.
- Đổi tên khóa và đổi thứ tự viết vẫn không tách được khỏi nhau.
- Chỉ đo trên validation, 76 mẫu, sáu tháng, một model.
- **Ghi chú 26/12/2026 ([tài liệu 78](78-rerun-noise.md)):** mức nhiễu chạy lại ở bản Instruct đã được đo. Chạy
  lại tháng 7/2024 của phía cũ (run `20261220T044731Z-72a44373`) cho cùng hướng ở cả 52 quyết định cuối (13 mẫu,
  bốn nhánh) và cùng câu trả lời ở 125/126 yêu cầu. Các thay đổi ở đây (tỉ lệ trả lời, 16–34 hướng trên 76 mẫu,
  tỉ lệ UP của HAF) vì thế không phải do chạy lại. Phép đo chỉ có một tháng, 13 mẫu.

**Liên hệ với tài liệu đã đọc** (chi tiết và mức đã đọc ở [tài liệu 67](67-literature-update-202612.md), mục C)

- Tam và cộng sự (2024) ghi nhận hiện tượng cùng loại: ở chế độ JSON, GPT-3.5 luôn đặt khóa đáp án
  trước khóa lý do.
- Kumar và cộng sự (2026) so hai thứ tự trường trên năm model. Với model nhỏ và JSON, đặt đáp án
  trước làm độ đúng giảm rất mạnh ở bài toán nhiều bước (GSM8K, Gemma3-4B: 83,5% xuống 27,5%), giảm
  ít ở MMLU và không giảm ở LogicBench. Bài đó yêu cầu định dạng qua prompt và không đo tỉ lệ từ
  chối trả lời.
- Kết quả ở đây khớp với hướng đó ở một điểm: mức ảnh hưởng của thứ tự tùy bài toán. Với bài chọn
  hướng giá, thứ tự làm đổi việc model có trả lời hay không, không làm câu trả lời đúng hơn.

**Ý nghĩa với các tài liệu trước**

- So sánh model chính với bản Instruct ở tài liệu 66 vẫn gộp hai khác biệt (model và thứ tự viết).
  Kết quả ở đây cho thấy khác biệt thứ hai không nhỏ: giữa hai phía, hướng khác nhau ở 16–34 trong
  76 mẫu tùy nhánh. Con số này gồm cả nhiễu chạy lại chưa đo.
- Không số nào đã khóa thay đổi.
