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
  phân tích hậu kiểm thăm dò (tài liệu 68). Kết quả test của bản Instruct (tài liệu 66) chưa được
  đánh giá khi viết tài liệu này, nên chưa được dùng làm bằng chứng.

## Tóm tắt bằng chứng

- Theo Macro-F1, không nhánh LLM nào hơn hai baseline giá Q3 (0,483) và Q4 (0,460); HAF đạt 0,386.
- RQ2 (HAF trừ L2) là −0,011, khoảng [−0,117; 0,099]: ưu thế trên validation không lặp lại.
- Mọi nhánh LLM nói UP ở 77–95% số mẫu chúng trả lời, trong khi nhãn UP chỉ khoảng 52%; khoảng
  tin cậy của hiệu số đều không chứa 0 (tài liệu 68, thăm dò).
- Độ tự tin mô hình nêu ra gần như không phân biệt đúng và sai (HAF: Brier 0,330, ECE 0,294).
- A5 (HAF bỏ bước kiểm chứng) trùng HAF ở 97,7% mẫu, kappa 0,93: bước kiểm chứng hầu như không đổi
  hướng dự đoán.
- Cổng thời gian có tác dụng rõ (RQ1 = 0,329) và D2 không cổng có Macro-F1 cao hơn L1 0,075 (chỉ
  số phụ): thông tin chưa công bố có giúp nhánh không cổng.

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

### P2. Lời nhắc buộc xét cả hai phía trước khi kết luận

- **Là gì:** sửa lời nhắc để mô hình nêu lý do cho UP và lý do cho DOWN, mỗi lý do phải có trích
  dẫn, rồi mới chọn hướng.
- **Vì sao:** độ lệch về UP xuất hiện ở mọi kiến trúc (RAG, một tác tử, phân cấp), nên nhiều khả năng
  nó đến từ mô hình hoặc lời nhắc chứ không từ cách tổ chức tác tử.
- **Cần gì:** một bộ lời nhắc mới, chạy lại tập phát triển và validation, khóa test mới; chạy trên
  giai đoạn chưa nhìn. Thời gian chạy tương đương một lượt pipeline đầy đủ.
- **Rủi ro:** mô hình 4B có thể viết hai phía cho đủ thủ tục rồi vẫn chọn UP; lời nhắc dài hơn làm
  chật cửa sổ ngữ cảnh 4.096 token và có thể tăng lỗi lược đồ.

### P3. Thiết kế lại bước kiểm chứng thành bước phản biện

- **Là gì:** thay verifier hiện tại bằng một tác tử được giao nhiệm vụ tìm bằng chứng ngược với dự
  đoán, và chỉ giữ dự đoán nếu bằng chứng ngược yếu hơn.
- **Vì sao:** A5 gần như trùng HAF (kappa 0,93): verifier hiện tại hầu như không tác động tới hướng
  dự đoán, nên chi phí của nó (thêm lượt gọi) chưa đem lại gì.
- **Cần gì:** module tác tử mới (không sửa module đã ghim), đăng ký, chạy lại các nhánh HAF; mỗi mẫu
  tốn thêm lượt gọi so với khoảng 5,9 lượt và 134 giây hiện nay.
- **Rủi ro:** bước phản biện có thể chỉ làm tăng số lần từ chối trả lời, như HAF đã từ chối nhiều
  hơn L2 mà không phân loại tốt hơn.

### P4. Cho tác tử thấy tín hiệu giá đơn giản

- **Là gì:** thêm vào bằng chứng của tác tử một dòng tín hiệu động lượng 20 phiên (đúng như Q3), tính
  từ giá có trước thời điểm quyết định.
- **Vì sao:** baseline giá Q3 không lệch về UP và có Macro-F1 cao hơn mọi nhánh LLM.
- **Cần gì:** công cụ mới đọc bảng giá đã niêm phong, kiểm tra cổng thời gian cho công cụ đó, lời
  nhắc mới, đăng ký và giai đoạn chưa nhìn.
- **Rủi ro:** câu hỏi nghiên cứu đổi từ "tác tử đọc tài liệu có dự báo được không" sang "tác tử có
  thêm gì vào tín hiệu giá không"; nếu mô hình chỉ chép lại tín hiệu thì kết quả chỉ là Q3.

### P5. Độ tự tin từ sự nhất quán thay vì con số mô hình tự nêu

- **Là gì:** gọi mô hình nhiều lần với temperature lớn hơn 0 và lấy tỉ lệ đồng ý làm độ tự tin, dùng
  nó cho ngưỡng từ chối trả lời.
- **Vì sao:** độ tự tin tự nêu chỉ dùng vài mức (0,70–0,85) và không tăng theo độ chính xác; ngưỡng
  abstention chọn trên validation là 0 cho mọi nhánh LLM, tức là con số đó không dùng được.
- **Cần gì:** đổi thiết lập chạy (temperature, số lần gọi), đăng ký; thời gian chạy nhân lên theo số
  lần gọi, trên một máy xách tay.
- **Rủi ro:** chi phí lớn; với độ lệch UP mạnh, các lần gọi có thể đồng ý với nhau mà vẫn sai.

### P6. Mô hình lớn hơn hoặc khác họ

- **Là gì:** chạy cùng pipeline với một mô hình lớn hơn (ví dụ 8B hoặc 14B) hoặc khác họ.
- **Vì sao:** mọi nhánh dùng mô hình 4B đều dưới baseline giá; chưa biết giới hạn nằm ở kích thước
  mô hình hay ở thiết kế.
- **Cần gì:** tải mô hình mới, đăng ký biến thể như tài liệu 66, kiểm tra runtime trước; bộ nhớ và
  thời gian chạy của máy hiện tại có thể không đủ.
- **Rủi ro:** thay mô hình đổi nhiều thứ cùng lúc nên khó quy kết quả cho một nguyên nhân; chi phí
  chạy cao nhất trong các đề xuất.

### P7. Chi phí giao dịch thực tế hơn cho danh mục

- **Là gì:** bổ sung trượt giá, lô 100 cổ phiếu, thanh khoản và biên độ trần/sàn vào phần mô phỏng
  danh mục (giới hạn đã nêu ở tài liệu 64).
- **Vì sao:** kết quả danh mục hiện chỉ trừ phí, nên chưa phản ánh việc lệnh có thể không khớp.
- **Cần gì:** module đánh giá mới đọc run đã niêm phong; không gọi mô hình. Cần dữ liệu giá trần/sàn
  và khối lượng đã niêm phong.
- **Rủi ro:** thấp về kỹ thuật; nhưng chọn sau khi xem test nên chỉ là thăm dò, và không đổi được
  kết luận phân loại.

## Những việc đã nằm trong mục "cần người làm khóa luận quyết định"

Hai việc sau không phải đề xuất mới, nên chỉ nhắc lại để đủ: hoàn tất robustness chỉ báo cáo cho
tháng 11–12/2025 (tài liệu 63) và chẩn đoán runtime đã đăng ký ở tài liệu 66. Cả hai cần người
làm khóa luận đồng ý vì liên quan tới bản Ollama trên máy.

## Giới hạn

- Các đề xuất dựa trên kết quả của một mô hình 4B, 13 mã và 12 tháng; bằng chứng hậu kiểm là thăm
  dò, chưa hiệu chỉnh cho nhiều phép so sánh.
- Danh sách không xếp hạng theo mức hứa hẹn; chọn đề xuất nào là quyết định của người làm khóa
  luận.
