# 69. Đề xuất cải tiến (chưa chạy, để người làm khóa luận chọn)

## Tính chất của tài liệu này

- **Không có đề xuất nào ở đây đã được chạy.** Không có lời nhắc, mô hình, ngưỡng, cấu hình hay
  bằng chứng nào bị đổi; khóa test chính và khóa test của bản Instruct vẫn nguyên.
- **Mọi đề xuất đều ra đời sau khi kết quả tập test đã được đọc** (tài liệu 64, 68). Vì vậy bất kỳ
  thí nghiệm nào làm theo các đề xuất này cũng là thí nghiệm sau khi đã xem test. Nó **không thể
  thay thế kết quả đã khóa** của RQ1, RQ2, RQ3, và không được dùng 13 mã × 12 tháng của năm 2025
  để chọn cấu hình rồi báo cáo như kết quả test.
- Nếu muốn có kết quả có giá trị kiểm định, đề xuất phải được **đăng ký trước** (cấu hình, chỉ tiêu,
  cách so sánh) và đánh giá trên một giai đoạn **chưa ai nhìn** (ví dụ các tháng sau tập test, khi
  đã có giá và ngày công bố). Kết quả đó vẫn chỉ là thí nghiệm bổ sung, báo cạnh kết quả chính.
- Bằng chứng dùng ở đây: kết quả test chính (tài liệu 64), robustness chỉ báo cáo (tài liệu 63),
  phân tích hậu kiểm thăm dò (tài liệu 68), và kết quả test của bản Instruct (tài liệu 66). Bảy đề
  xuất được viết trước khi có kết quả bản Instruct; phần bằng chứng từ bản đó được thêm sau, ở mục
  riêng và ở dòng "Bằng chứng từ bản Instruct" của các đề xuất có liên quan.

## Tóm tắt bằng chứng từ bản chính

- Theo Macro-F1, không nhánh LLM nào hơn hai baseline giá Q3 (0,483) và Q4 (0,460); HAF đạt 0,386.
- RQ2 (HAF trừ L2) là −0,011, khoảng [−0,117; 0,099]: ưu thế trên validation không lặp lại.
- Mọi nhánh LLM nói UP ở 77–95% số mẫu chúng trả lời, trong khi nhãn UP chỉ khoảng 52%; khoảng
  tin cậy của hiệu số đều không chứa 0 (tài liệu 68, thăm dò).
- Độ tự tin mô hình nêu ra gần như không phân biệt đúng và sai (HAF: Brier 0,330, ECE 0,294).
- A5 (HAF bỏ bước kiểm chứng) trùng HAF ở 97,7% mẫu, kappa 0,93: bước kiểm chứng hầu như không đổi
  hướng dự đoán.
- Cổng thời gian có tác dụng rõ (RQ1 = 0,329) và D2 không cổng có Macro-F1 cao hơn L1 0,075 (chỉ
  số phụ): thông tin chưa công bố có giúp nhánh không cổng.

## Bằng chứng thêm từ bản Instruct

Bản Instruct giữ nguyên lời nhắc, bằng chứng và pipeline, chỉ đổi mô hình; nhưng nó cũng chạy trên
một phiên bản Ollama khác. Vì vậy mọi khác biệt dưới đây **không quy được cho riêng mô hình**.

- Macro-F1 của biến thể trừ bản chính (so sánh đã đăng ký, trên mẫu chung): L1 +0,013 (chưa kết
  luận), L2 +0,102 và HAF +0,088 (p sau Holm đều là 0,042, sát ngưỡng 0,05).
- Khả năng phân biệt hướng giá vẫn quanh mức đoán ngẫu nhiên: balanced accuracy của L2 là 0,531, của
  HAF là 0,475.
- L2 của biến thể có Macro-F1 0,496, cao hơn Q3 (0,483) và Q4 (0,460) về con số, nhưng hiệu số này
  không được đăng ký và không được kiểm định. HAF đạt 0,458, thấp hơn cả hai.
- RQ2 của biến thể là −0,021, khoảng [−0,107; 0,073], chưa kết luận, giống bản chính.
- Tỉ lệ dự đoán UP vẫn cao: D2 100%, L1 91%, L2 79%, HAF 69%. Riêng ở HAF khoảng tin cậy của độ
  lệch chứa 0 nên chưa kết luận (tài liệu 68, thăm dò).
- Độ tự tin vẫn không khớp với tỉ lệ đúng (ECE 0,252 ở HAF và 0,258 ở L2).
- D2 trừ L1 về Macro-F1 là −0,059, ngược dấu với bản chính (+0,075). Dấu hiệu "thông tin chưa công bố
  làm tăng Macro-F1" vì vậy không lặp lại; không nên dựa vào nó để chọn đề xuất.

## Các đề xuất

### P1. Hiệu chỉnh độ lệch về UP sau khi mô hình trả lời

- **Là gì:** giữ nguyên mô hình và lời nhắc, thêm một bước hậu xử lý: đổi xác suất UP mô hình nêu
  ra theo một ngưỡng hoặc một phép hiệu chỉnh tiên nghiệm lớp (prior correction) học trên tập
  validation.
- **Vì sao:** độ lệch về UP là đặc điểm rõ nhất của mọi nhánh LLM (tài liệu 68), và nó kéo Macro-F1
  xuống vì lớp DOWN gần như không được dự đoán.
- **Cần gì:** không cần gọi lại mô hình, chỉ đọc các run đã niêm phong; một module đánh giá mới và
  bản đăng ký trước cách chọn ngưỡng.
- **Rủi ro:** nhãn validation lệch hẳn về DOWN (17 UP, 59 DOWN) còn test thì cân bằng, nên một
  ngưỡng học trên validation có thể sửa quá tay. Độ tự tin mô hình gần như không mang thông tin,
  nên đổi ngưỡng có thể chỉ đổi tỉ lệ UP/DOWN mà không làm phân loại tốt hơn. Áp lên năm 2025 thì
  chỉ là thăm dò.
- **Bằng chứng từ bản Instruct:** L2 và HAF dự đoán hai lớp đều hơn và có Macro-F1 cao hơn, nhưng
  balanced accuracy vẫn quanh 0,5. Điều này khớp với rủi ro nêu trên: bớt lệch có thể nâng Macro-F1 mà
  không thêm khả năng phân biệt, nên nếu chọn P1 thì phải báo balanced accuracy và MCC bên cạnh.
- **Đã thử ngày 23/12/2026** (module `final_debias.py`, không gọi model, chỉ đọc run đã niêm phong):
  - Điểm cho UP của mỗi mẫu là độ tự tin nếu nhánh nói UP, một trừ độ tự tin nếu nói DOWN. Ngưỡng
    được chọn trên validation theo balanced accuracy cao nhất, rồi áp nguyên lên test.
  - **Độ tự tin gần như không xếp được mẫu:** AUC trên validation là 0,40–0,51 ở mọi nhánh của
    bản chính và 0,45–0,59 ở bản Instruct; trên test là 0,42–0,62, và chiều đổi giữa hai tập.
  - **Kết quả trên test** (balanced accuracy, trước → sau khi dời ngưỡng):

| Nhánh | Bản chính | Bản Instruct |
|---|---|---|
| L1 | 0,468 → 0,544 (UP 89% → 37%) | 0,496 → 0,515 (UP 91% → 15%) |
| D2 | 0,543 → 0,500 | 0,500 → 0,493 |
| L2 | 0,508 → 0,508 (ngưỡng 0,7 không đổi dự đoán nào) | 0,531 → 0,477 (UP 79% → 18%) |
| HAF | 0,431 → 0,439 | 0,475 → 0,479 (UP 69% → 17%) |

  - Không nhánh nào có khoảng tin cậy của hiệu số balanced accuracy nằm hẳn trên 0. Riêng L1 của
    bản chính có Macro-F1 tăng 0,157 [0,062; 0,251], nhưng đó là do nhánh này gần như luôn nói UP:
    chỉ cần nói DOWN nhiều hơn là Macro-F1 tăng, trong khi balanced accuracy chưa kết luận. D2 của
    bản chính còn kém đi.
  - Ở bản Instruct, ngưỡng học trên validation (tập mà nhãn DOWN chiếm 78%) sửa quá tay: tỉ lệ UP
    tụt xuống dưới 20%.
  - **Kết luận:** P1 không được dùng. Độ lệch về UP không sửa được bằng hậu xử lý, vì độ tự tin mô
    hình nêu ra không mang thông tin về hướng giá. Lượt phân tích: `20261223T081202Z-c2ec27fc` (bản
    chính), `20261223T081741Z-77645d1e` (bản Instruct).

### P2. Lời nhắc buộc xét cả hai phía trước khi kết luận

- **Là gì:** sửa lời nhắc để mô hình nêu lý do cho UP và lý do cho DOWN, mỗi lý do phải có trích
  dẫn, rồi mới chọn hướng.
- **Vì sao:** độ lệch về UP xuất hiện ở mọi kiến trúc (RAG, một tác tử, phân cấp), nên nhiều khả năng
  nó đến từ mô hình hoặc lời nhắc chứ không từ cách tổ chức tác tử.
- **Cần gì:** một bộ lời nhắc mới, chạy lại tập phát triển và validation, khóa test mới; chạy trên
  giai đoạn chưa nhìn. Thời gian chạy tương đương một lượt pipeline đầy đủ.
- **Rủi ro:** mô hình 4B có thể viết hai phía cho đủ thủ tục rồi vẫn chọn UP; lời nhắc dài hơn làm
  chật cửa sổ ngữ cảnh 4.096 token và có thể tăng lỗi lược đồ.
- **Bằng chứng từ bản Instruct:** cùng lời nhắc nhưng L2 và HAF bớt lệch về con số (chênh lệch này
  không được kiểm định), gợi ý rằng lời nhắc không phải yếu
  tố duy nhất và mô hình hoặc runtime có thể cũng góp phần. L1 và D2 vẫn gần như luôn nói UP, nên chưa loại
  được vai trò của lời nhắc.
- **Trạng thái: đã thử, không dùng** (tài liệu 70; bản v2.1, chỉ cho nhánh L2, trên model và
  runtime của bản Instruct).
  - Validation: tỉ lệ dự đoán UP giảm từ 84% xuống 73%, balanced accuracy +0,014 (chưa kết luận).
  - Test 2025 (thăm dò): tỉ lệ dự đoán UP chỉ giảm từ 79% xuống 77%; Macro-F1 −0,021 và balanced
    accuracy −0,021, cả hai chưa kết luận.
  - Trích dẫn hợp lệ (94% lên 100%) và tỉ lệ sai số liệu (11,2% xuống 4,4%; theo cách sửa ở tài
    liệu 73 là 9,4% xuống 2,7%) tốt hơn nhưng chưa được kiểm định, và một phần có thể do câu trả lời ngắn hơn.
    Tài liệu 74 cho thấy phần chênh về trích dẫn chỉ là do bản Instruct viết ID sai dạng (`/R2`), và thử ba
    bước dọn tất định sau khi model trả lời: đọc lại ID, sửa dòng trích, sửa dạng số.

### P3. Thiết kế lại bước kiểm chứng thành bước phản biện

- **Là gì:** thay verifier hiện tại bằng một tác tử được giao nhiệm vụ tìm bằng chứng ngược với dự
  đoán, và chỉ giữ dự đoán nếu bằng chứng ngược yếu hơn.
- **Vì sao:** A5 gần như trùng HAF (kappa 0,93): verifier hiện tại hầu như không tác động tới hướng
  dự đoán, nên chi phí của nó (thêm lượt gọi) chưa đem lại gì.
- **Cần gì:** module tác tử mới (không sửa module đã ghim), đăng ký, chạy lại các nhánh HAF; mỗi mẫu
  tốn thêm lượt gọi so với khoảng 5,9 lượt và 134 giây hiện nay.
- **Rủi ro:** bước phản biện có thể chỉ làm tăng số lần từ chối trả lời, như HAF đã từ chối nhiều
  hơn L2 mà không phân loại tốt hơn.
- **Bằng chứng từ bản Instruct:** biến thể không chạy A5, nên không cho biết gì thêm về bước kiểm
  chứng. RQ2 chưa kết luận, tức là vẫn chưa có bằng chứng HAF hơn L2.
- **Bằng chứng từ RQ3 với nhãn AI (23/12/2026):** 28 trong 98 nhận định của bảng chấm không có căn
  cứ, dù mọi ID trích dẫn đều hợp lệ. Bước kiểm số liệu có sẵn (số trong nhận định không có trong
  đoạn được trích) gắn cờ 9 trong 28 nhận định đó, và gắn cờ nhầm 5 trong 70 nhận định có căn cứ.
  Nếu chỉ bỏ các nhận định bị gắn cờ, tỉ lệ không có căn cứ trong bảng chấm giảm từ 28,6% (28/98)
  xuống 22,6% (19/84) nhưng mất 5 nhận định đúng. 19 nhận định còn lại sai về nội dung chứ không
  sai về con số, nên một bước phản biện phải đọc nghĩa của đoạn trích, không chỉ so con số. Con
  số này tính trên cùng bộ nhãn đã dùng để tìm ra nó, nên chỉ là gợi ý.
- **Trạng thái: đã thử phạm vi hẹp, có tín hiệu nhưng yếu** (tài liệu 71; model 4B đọc từng nhận định
  cùng bằng chứng nó trích). So với nhãn AI, model tìm được 20 trong 28 nhận định không có căn cứ và
  gắn cờ nhầm 12 trong 70; chỉ số Youden hơn bước kiểm số 0,29, khoảng [0,08; 0,52]. Kiểm lại trên
  157 nhận định mới (tài liệu 72): vẫn hơn bước kiểm số, nhưng chỉ tìm được 24 trong 54 và gắn cờ
  nhầm 20 trong 103, chưa đủ tốt để gắn vào HAF. Không liên quan tới khả năng dự báo hướng giá. Phần
  tác tử phản biện dự đoán vẫn chưa thử.

### P4. Cho tác tử thấy tín hiệu giá đơn giản

- **Là gì:** thêm vào bằng chứng của tác tử một dòng tín hiệu động lượng 20 phiên (đúng như Q3), tính
  từ giá có trước thời điểm quyết định.
- **Vì sao:** baseline giá Q3 không lệch về UP và có Macro-F1 cao hơn mọi nhánh LLM.
- **Cần gì:** công cụ mới đọc bảng giá đã niêm phong, kiểm tra cổng thời gian cho công cụ đó, lời
  nhắc mới, đăng ký và giai đoạn chưa nhìn.
- **Rủi ro:** câu hỏi nghiên cứu đổi từ "tác tử đọc tài liệu có dự báo được không" sang "tác tử có
  thêm gì vào tín hiệu giá không"; nếu mô hình chỉ chép lại tín hiệu thì kết quả chỉ là Q3.
- **Bằng chứng từ bản Instruct:** câu "cao hơn mọi nhánh LLM" chỉ đúng với bản chính; L2 của biến thể
  nhỉnh hơn Q3 về con số, chưa kiểm định. Lý do cho P4 vì vậy yếu đi một phần.

### P5. Độ tự tin từ sự nhất quán thay vì con số mô hình tự nêu

- **Là gì:** gọi mô hình nhiều lần với temperature lớn hơn 0 và lấy tỉ lệ đồng ý làm độ tự tin, dùng
  nó cho ngưỡng từ chối trả lời.
- **Vì sao:** độ tự tin tự nêu chỉ dùng vài mức (0,70–0,85) và không tăng theo độ chính xác; ngưỡng
  abstention chọn trên validation là 0 cho mọi nhánh LLM, tức là con số đó không dùng được.
- **Cần gì:** đổi thiết lập chạy (temperature, số lần gọi), đăng ký; thời gian chạy nhân lên theo số
  lần gọi, trên một máy xách tay.
- **Rủi ro:** chi phí lớn; với độ lệch UP mạnh, các lần gọi có thể đồng ý với nhau mà vẫn sai.
- **Bằng chứng từ bản Instruct:** ngưỡng chọn trên validation khác 0 ở L1 (0,70) và L2 (0,65), nhưng
  khi áp dụng thì L2 không đổi và L1 chỉ từ 0,399 lên 0,404. Độ tự tin tự nêu vẫn ít giá trị sử dụng,
  nên lý do cho P5 vẫn còn.

### P6. Mô hình lớn hơn hoặc khác họ

- **Là gì:** chạy cùng pipeline với một mô hình lớn hơn (ví dụ 8B hoặc 14B) hoặc khác họ.
- **Vì sao:** mọi nhánh dùng mô hình 4B đều dưới baseline giá; chưa biết giới hạn nằm ở kích thước
  mô hình hay ở thiết kế.
- **Cần gì:** tải mô hình mới, đăng ký biến thể như tài liệu 66, kiểm tra runtime trước; bộ nhớ và
  thời gian chạy của máy hiện tại có thể không đủ.
- **Rủi ro:** thay mô hình đổi nhiều thứ cùng lúc nên khó quy kết quả cho một nguyên nhân; chi phí
  chạy cao nhất trong các đề xuất.
- **Bằng chứng từ bản Instruct:** câu "đều dưới baseline giá" chỉ đúng với bản chính. Một mô hình khác
  cùng cỡ 4B đã đi kèm thay đổi Macro-F1 khoảng 0,09–0,10 ở L2 và HAF, nên kết quả nhạy với việc
  chọn mô hình hoặc runtime. Nó chưa cho thấy mô hình lớn hơn sẽ phân biệt hướng giá tốt hơn. Nếu
  chọn P6, nên giữ cố định phiên bản Ollama cho cả hai bên để không lẫn hai yếu tố như lần này.

### P7. Chi phí giao dịch thực tế hơn cho danh mục

- **Là gì:** bổ sung trượt giá, lô 100 cổ phiếu, thanh khoản và biên độ trần/sàn vào phần mô phỏng
  danh mục (giới hạn đã nêu ở tài liệu 64).
- **Vì sao:** kết quả danh mục hiện chỉ trừ phí, nên chưa phản ánh việc lệnh có thể không khớp.
- **Cần gì:** module đánh giá mới đọc run đã niêm phong; không gọi mô hình. Cần dữ liệu giá trần/sàn
  và khối lượng đã niêm phong.
- **Rủi ro:** thấp về kỹ thuật; nhưng chọn sau khi xem test nên chỉ là thăm dò, và không đổi được
  kết luận phân loại.
- **Bằng chứng từ bản Instruct:** không nhánh nào có lãi sau phí (L2 −0,1%, HAF −4,1%). Thêm chi phí
  thực tế thường chỉ làm kết quả thấp hơn, nên P7 giúp mô tả đúng hơn chứ khó đổi nhận định này.
- **Trạng thái: đã làm phần lô, biên độ, bước giá và trần khối lượng** (tài liệu 76; không gọi model).
  Ở vốn 1 tỷ đồng và một bước giá trượt, khoản lỗ của HAF trên test tăng từ 3,3% lên 6,2%, của L2 từ
  6,0% lên 10,5%; lãi của Q3 còn +0,6%. Bảy lệnh bán của HAF gặp giá sàn, đều trong cửa sổ kết thúc
  ngày 08/04/2025. Thứ tự các nhánh và mọi nhận định phân loại không đổi.

## Những việc đã nằm trong mục "cần người làm khóa luận quyết định"

Hai việc sau không phải đề xuất mới, nên chỉ nhắc lại để đủ: hoàn tất robustness chỉ báo cáo cho
tháng 11–12/2025 (tài liệu 63) và chẩn đoán runtime đã đăng ký ở tài liệu 66. Cả hai cần người
làm khóa luận đồng ý vì liên quan tới bản Ollama trên máy.

## Giới hạn

- Các đề xuất dựa trên kết quả của hai mô hình 4B cùng họ, 13 mã và 12 tháng; bằng chứng hậu kiểm là thăm
  dò, chưa hiệu chỉnh cho nhiều phép so sánh.
- Danh sách không xếp hạng theo mức hứa hẹn; chọn đề xuất nào là quyết định của người làm khóa
  luận.
