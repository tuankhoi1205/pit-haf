# 67 — Tài liệu tham khảo bổ sung (12/2026)

Ngày 21/12/2026. Tài liệu này liệt kê các bài báo chưa có trong hồ sơ dự án và có ích cho phần
tổng quan, phần phương pháp và phần giới hạn của khóa luận. Nó bổ sung cho
[ma trận literature](02-literature-contributions.md), không thay thế.

## Cách tìm và mức đã kiểm

- **Nguồn:** tìm trên dữ liệu mô tả của arXiv ngày 21/12/2026. Tên bài, tác giả, ngày đăng và mã
  bài lấy trực tiếp từ arXiv.
- **Mức đã đọc:** mới đọc phần tóm tắt của từng bài, chưa đọc toàn văn. Cột "nội dung" bên dưới
  diễn đạt lại phần tóm tắt.
- **Trước khi trích vào khóa luận:** đọc toàn văn, và ghi phiên bản bài đã đọc.
- **Chưa tìm thấy:** bài dùng LLM cho dự báo cổ phiếu Việt Nam. Các truy vấn theo từ khóa
  "Vietnam" cùng "stock" trên arXiv không trả về bài phù hợp; cần tìm thêm ở tạp chí trong nước.

## A. Look-ahead bias và mô hình point-in-time

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Wu và Yang (2026), *Look-Ahead Bias and Point-in-Time Modeling in LLM-Based Financial Forecasting: A Survey*, [arXiv:2612.13003](https://arxiv.org/abs/2612.13003) | Bài khảo sát về phát hiện và giảm look-ahead bias khi dùng LLM trong tài chính. Chia thành ba hướng: model ngôn ngữ point-in-time, cách giảm rò rỉ cho model không point-in-time, và cách phát hiện rò rỉ. | Chương 1: đặt đề tài vào bản đồ chung. PiT-HAF thuộc hướng thứ hai và chỉ chặn rò rỉ ở phía bằng chứng được truy xuất. |
| Brini (2026), *Point-in-Time Encoders for Earnings Calls*, [arXiv:2611.14325](https://arxiv.org/abs/2611.14325) | Bộ mã hóa văn bản dùng cho truy xuất cũng có thể rò rỉ nếu nó được huấn luyện trên văn bản viết sau ngày quyết định. Tác giả huấn luyện các phiên bản theo từng mốc năm. | Chương 2: PiT-HAF truy xuất bằng BM25, không có bộ mã hóa được huấn luyện, nên không có đường rò rỉ này. |
| Li và cộng sự (2026), *FinCutBench*, [arXiv:2611.11588](https://arxiv.org/abs/2611.11588) | Bộ đo xem kiến thức tài chính trong tham số của một model kéo dài tới thời điểm nào. Giới hạn ngày ở đầu vào không chặn được phần kiến thức này. | Chương 5, giới hạn: cổng thời gian không chặn kiến thức sẵn có trong tham số của Qwen3. |
| Lee và cộng sự (2026), *PALM: Point-in-Time Adaptation for Financial Language Models*, [arXiv:2609.30316](https://arxiv.org/abs/2609.30316) | Model ngôn ngữ point-in-time được phát hành theo từng năm; bài xét việc có cần huấn luyện lại mỗi năm hay không và đề xuất cách thích nghi. | Chương 1: hướng xử lý ở phía model, khác hướng của đề tài. |
| Oda và Izumi (2026), *Undated but Datable*, [arXiv:2612.28838](https://arxiv.org/abs/2612.28838) | Xóa ngày tháng khỏi tin tức không đủ: model vẫn đoán được thời điểm của bài, và độ chính xác dự báo cao chủ yếu ở các bài nó đoán đúng năm. | Chương 1 và chương 5: lý do không dùng cách che ngày, và một giới hạn khi diễn giải kết quả. |

## B. Đánh giá trung thực và kết quả âm

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Li và cộng sự (2025), *Can LLM-based Financial Investing Strategies Outperform the Market in Long Run?* (FINSABER), [arXiv:2505.07078](https://arxiv.org/abs/2505.07078) | Phần lớn đánh giá chiến lược LLM dùng khoảng thời gian ngắn và ít mã, nên đánh giá quá cao hiệu quả. Bài dựng khung backtest dài hơn và rộng hơn. | Chương 5: bối cảnh cho kết quả các nhánh LLM không hơn baseline giá đơn giản. |
| Gençay (2026), *What survives honest evaluation?*, [arXiv:2608.27734](https://arxiv.org/abs/2608.27734) | Chặn look-ahead bằng cấu trúc (công cụ chỉ thấy đặc trưng hợp lệ) và tính tới số lần thử khi báo cáo chiến lược. Kiểm định thống kê không thay được việc chặn bằng cấu trúc. | Chương 2 và chương 5: cùng quan điểm với cổng thời gian và khóa test đăng ký trước. |
| Kapoor và Narayanan (2022), *Leakage and the Reproducibility Crisis in ML-based Science*, [arXiv:2207.07048](https://arxiv.org/abs/2207.07048) | Phân loại các kiểu rò rỉ dữ liệu trong nghiên cứu dùng học máy và hậu quả với khả năng tái lập. | Chương 1 và chương 3: gọi tên kiểu rò rỉ theo thời gian và lý do cần khóa. |
| Lopez-Lira và Tang (2023), *Can ChatGPT Forecast Stock Price Movements?*, [arXiv:2304.07619](https://arxiv.org/abs/2304.07619) | Một trong các bài đầu tiên báo cáo LLM dự báo được lợi suất từ tiêu đề tin. | Chương 1: xuất phát điểm của hướng nghiên cứu. |
| Cheng và cộng sự (2024), *Dated Data: Tracing Knowledge Cutoffs in Large Language Models*, [arXiv:2403.12958](https://arxiv.org/abs/2403.12958) | Mốc kiến thức thực tế của một model có thể khác mốc được công bố. | Chương 5, giới hạn về kiến thức trong tham số. |

## C. Đầu ra có cấu trúc và model nhỏ

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Tam và cộng sự (2024), *Let Me Speak Freely?*, [arXiv:2408.02442](https://arxiv.org/abs/2408.02442) | Buộc model trả lời theo định dạng như JSON làm giảm khả năng suy luận so với trả lời tự do. | Chương 5, giới hạn: pipeline buộc model trả JSON ngay, không có phần suy luận. |
| Ray (2026), *The Constraint Tax*, [arXiv:2605.26128](https://arxiv.org/abs/2605.26128) | Với model nhỏ (bài xét model dưới 3 tỷ tham số), ràng buộc cứng lên đầu ra có thể làm giảm độ đúng của câu trả lời, không chỉ đổi hình thức. | Như trên. Model của khóa luận có 4 tỷ tham số, lớn hơn nhóm bài xét một chút. |
| Fan (2026), *Capacity, Not Format*, [arXiv:2606.09410](https://arxiv.org/abs/2606.09410) | Chi phí của định dạng có cấu trúc phụ thuộc vào năng lực còn dư của model: model mạnh gần như không bị ảnh hưởng, model yếu bị ảnh hưởng nặng. | Như trên; cũng là bối cảnh cho biến thể có suy luận đã dừng. |
| Yang và cộng sự (2025), *Qwen3 Technical Report*, [arXiv:2505.09388](https://arxiv.org/abs/2505.09388) | Báo cáo kỹ thuật của họ model Qwen3, gồm chế độ có suy luận và không suy luận. | Chương 3: mô tả model; chương 5: hai biến thể. |

## D. Tính không xác định và tái lập

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Atil và cộng sự (2024), *Non-Determinism of "Deterministic" LLM Settings*, [arXiv:2408.04667](https://arxiv.org/abs/2408.04667) | Cùng đầu vào và thiết lập tưởng là xác định, đầu ra của LLM vẫn có thể khác nhau giữa các lần chạy. | Chương 3 và chương 5: lý do lưu mọi phản hồi và replay không gọi model. |
| Yuan và cộng sự (2025), *Understanding and Mitigating Numerical Sources of Nondeterminism in LLM Inference*, [arXiv:2506.09501](https://arxiv.org/abs/2506.09501) | Đổi cấu hình hệ thống (kích thước lô, số GPU, phiên bản GPU) làm đổi văn bản sinh ra; ảnh hưởng rõ nhất ở model suy luận. | Chương 5: việc đổi phiên bản Ollama làm đổi văn bản đầu ra, và lý do cố định runtime. |

## E. Thiên lệch hướng dự báo

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Zhao và cộng sự (2021), *Calibrate Before Use*, [arXiv:2102.09690](https://arxiv.org/abs/2102.09690) | Model ngôn ngữ dùng làm bộ phân loại có thiên lệch về một số nhãn, tùy vào prompt. Bài xét trường hợp có ví dụ mẫu trong prompt. | Chương 5, thảo luận về việc các nhánh LLM chọn UP quá nhiều. Bối cảnh khác (pipeline không dùng ví dụ mẫu), nên chỉ dùng làm bằng chứng chung. |
| Lee và cộng sự (2025), *Your AI, Not Your View: The Bias of LLMs in Investment Analysis*, [arXiv:2507.20957](https://arxiv.org/abs/2507.20957) | LLM có thiên lệch đầu tư sẵn có, bộc lộ khi kiến thức trong tham số mâu thuẫn với dữ liệu thị trường. | Chương 5, thảo luận về thiên lệch UP. |
| Hu và Zhao (2026), *Fin-Bias*, [arXiv:2605.09106](https://arxiv.org/abs/2605.09106), ACL 2026 Findings | Đo quyết định đầu tư của LLM khi ngữ cảnh chứa ý kiến có thiên lệch của con người. | Chương 5: một giả thuyết cần kiểm là báo cáo phân tích thường nghiêng về khuyến nghị mua và model đi theo. Khóa luận chưa kiểm giả thuyết này. |

## F. Chỉ số và phương pháp

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Opitz và Burst (2019), *Macro F1 and Macro F1*, [arXiv:1911.03347](https://arxiv.org/abs/1911.03347) | Có hai công thức Macro-F1 cho kết quả khác nhau; bài khuyên nêu rõ công thức đang dùng. | Chương 5: nêu rõ công thức Macro-F1 của bộ đánh giá. |
| Koa và cộng sự (2024), *Learning to Generate Explainable Stock Predictions using Self-Reflective Large Language Models*, [arXiv:2402.03659](https://arxiv.org/abs/2402.03659) | Dự báo hướng giá kèm giải thích, có vòng tự phản tư. | Chương 1: công trình liên quan về dự báo có giải thích. |

## Việc chưa làm

- Chưa đọc toàn văn bài nào trong danh sách này.
- Chưa có tìm kiếm có hệ thống (nhật ký truy vấn, tiêu chí chọn, sàng lọc), nên khóa luận chưa thể
  viết rằng không có công trình nào tương tự.
- Chưa tìm ở nguồn ngoài arXiv.
