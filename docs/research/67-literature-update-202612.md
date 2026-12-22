# 67 — Tài liệu tham khảo bổ sung (12/2026)

Ngày 21/12/2026. Tài liệu này liệt kê các bài báo chưa có trong hồ sơ dự án và có ích cho phần
tổng quan, phần phương pháp và phần giới hạn của khóa luận. Nó bổ sung cho
[ma trận literature](02-literature-contributions.md), không thay thế.

## Cách tìm và mức đã kiểm

- **Nguồn:** tìm trên dữ liệu mô tả của arXiv ngày 21/12/2026. Tên bài, tác giả, ngày đăng và mã
  bài lấy trực tiếp từ arXiv.
- **Mức đã đọc:** mỗi hàng ghi rõ mức đã đọc. Hàng không ghi gì mới đọc phần tóm tắt, và cột
  "nội dung" diễn đạt lại phần tóm tắt. Hàng ghi "đọc toàn văn một phần" đã đọc trang HTML của
  arXiv; phần đọc nguyên văn được nêu trong hàng, phần còn lại chỉ đọc qua bản tóm tắt và chưa
  được dùng làm căn cứ.
- **Trước khi trích vào khóa luận:** đọc toàn văn, và ghi phiên bản bài đã đọc.
- **Chưa tìm thấy:** bài dùng LLM cho dự báo cổ phiếu Việt Nam. Các truy vấn theo từ khóa
  "Vietnam" cùng "stock" trên arXiv không trả về bài phù hợp; cần tìm thêm ở tạp chí trong nước.

## A. Look-ahead bias và mô hình point-in-time

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Wu và Yang (2026), *Look-Ahead Bias and Point-in-Time Modeling in LLM-Based Financial Forecasting: A Survey*, [arXiv:2612.13003](https://arxiv.org/abs/2612.13003) | Bài khảo sát đầu tiên riêng về chủ đề này, chia ba hướng: model ngôn ngữ point-in-time, cách giảm look-ahead bias cho model không point-in-time, và cách phát hiện, đo mức ảnh hưởng. Bài nói bằng chứng còn lẫn lộn và phần lớn là định tính. **Đọc toàn văn một phần (v1, 22/12/2026)**, đọc nguyên văn đến mục 5.1: nhóm can thiệp ở đầu vào (che tên, che ngày) dễ áp dụng nhưng có thể làm mất tín hiệu; mục 4.2 nói về truy xuất có lọc theo thời gian kèm kiểm tra từng nhận định. Bài nhấn mạnh model nền vẫn được huấn luyện trên dữ liệu về sau, nên các cách này không đạt nguyên tắc point-in-time. | Chương 1: đặt đề tài vào bản đồ chung. PiT-HAF thuộc hướng thứ hai, gần mục 4.2 (truy xuất lọc theo thời gian) nhưng chỉ lọc theo ngày công bố, không có bước kiểm tra nhận định trước khi dự báo; chặn rò rỉ ở phía bằng chứng, không ở tham số. |
| Brini (2026), *Point-in-Time Encoders for Earnings Calls*, [arXiv:2611.14325](https://arxiv.org/abs/2611.14325) | Bộ mã hóa dùng cho truy xuất cũng chịu look-ahead bias nếu đã đọc văn bản viết sau ngày quyết định. **Đọc toàn văn một phần (v2, 22/12/2026)**, đọc nguyên văn mục I–V: tác giả huấn luyện bộ mã hóa nhỏ (khoảng 34 triệu tham số) trên khoảng 412 nghìn cuộc gọi công bố kết quả kinh doanh, mỗi phiên bản theo một mốc năm 2010–2024, theo nhiều cách (từ đầu, nối tiếp, dựa trên ChronoBERT). Mức lợi do đọc văn bản tương lai xuất hiện ở cách nối tiếp, không thấy ở cách huấn luyện từ đầu, và gần bằng 0 khi dự báo lợi suất. Bài liệt kê BM25 là bộ truy xuất tham chiếu theo đếm từ, không có mốc thời gian. | Chương 2: PiT-HAF truy xuất bằng BM25, chỉ tính trên tập văn bản đã lọc theo ngày, nên không có đường rò rỉ qua bộ mã hóa. Bài này cũng xếp BM25 là phương pháp không có mốc huấn luyện. |
| Li và cộng sự (2026), *FinCutBench*, [arXiv:2611.11588](https://arxiv.org/abs/2611.11588) | Bộ câu hỏi trắc nghiệm theo từng tháng (9.000 câu, thị trường Trung Quốc và Mỹ, 1/2023–9/2026), hỏi model không kèm tài liệu để ước lượng tháng mà kiến thức tài chính trong tham số giảm xuống mức thấp. **Đọc toàn văn một phần (v2, 22/12/2026)**, đọc nguyên văn đến mục 5.3; phần kết quả chỉ đọc qua bản tóm tắt, chưa kiểm. Việc giới hạn ngày ở đầu vào không chặn kiến thức trong tham số là động cơ của bài, không phải điều bài kiểm bằng thí nghiệm. | Chương 5, giới hạn: cổng thời gian không chặn kiến thức sẵn có trong tham số của Qwen3. Chưa thấy kết quả cho đúng model Qwen3 4B trong phần đã đọc; không trích số mốc kiến thức của Qwen khi chưa đọc nguyên văn phần kết quả. |
| Lee và cộng sự (2026), *PALM: Point-in-Time Adaptation for Financial Language Models*, [arXiv:2609.30316](https://arxiv.org/abs/2609.30316) | PALM là một cách thích nghi, không phải bộ model: giữ nguyên model point-in-time có sẵn (ChronoGPT, DatedGPT), huấn luyện thêm một adapter hạng thấp trên tin tài chính công bố giữa mốc của model và ngày quyết định. **Đọc toàn văn một phần (v2, 22/12/2026)**, đọc nguyên văn phần mở đầu, phương pháp, thiết lập và bảng kết quả chính: dùng tin FNSPID của khoảng 1.100 mã Mỹ, chỉ số IC gộp tăng từ 1,63 lên 3,40 (×10⁻³) nhưng khoảng tin cậy 95% vẫn chứa 0. Bài không thấy model cũ hơn kém đi rõ rệt. Hàng cũ ghi sai rằng bài phát hành model theo năm; đã sửa. | Chương 1: hướng xử lý ở phía model, khác hướng của đề tài; chi phí huấn luyện thêm nhỏ nhưng vẫn cần model point-in-time sẵn có, điều không có cho Qwen3. |
| Oda và Izumi (2026), *Undated but Datable: Masked Bond-Market News and the Limits of LLM Backtests*, [arXiv:2612.28838](https://arxiv.org/abs/2612.28838) | Xóa ngày tháng khỏi tin không đủ: model vẫn đoán được năm của bài. **Đọc toàn văn một phần (v1, 22/12/2026)**, đọc nguyên văn đến mục 3.3: 300 bản bình luận buổi sáng về trái phiếu chính phủ Nhật 2015–2022, dự báo lợi suất 10 năm sau 20 phiên. Với model mạnh nhất bài xét, độ chính xác cân bằng là 81,2% ở bài đoán đúng năm và 50,4% ở bài đoán sai năm. Đây là quan hệ đo theo từng bài, không phải nhân quả; ở cách che mạnh hơn, model thứ hai không còn khác biệt rõ. Bài đề nghị báo cáo độ chính xác tách theo việc đoán đúng năm. | Chương 1 và chương 5: lý do không dùng cách che ngày, và một giới hạn khi diễn giải kết quả. Bối cảnh khác (trái phiếu Nhật, model lớn), nên chỉ dùng làm bằng chứng chung. |

## B. Đánh giá trung thực và kết quả âm

| Bài | Nội dung | Chỗ dùng trong khóa luận |
|---|---|---|
| Li và cộng sự (2025), *Can LLM-based Financial Investing Strategies Outperform the Market in Long Run?* (FINSABER), [arXiv:2505.07078](https://arxiv.org/abs/2505.07078) | Bài cho rằng đánh giá chiến lược LLM trên khoảng thời gian ngắn và ít mã làm hiệu quả trông cao hơn thực tế, và dựng khung backtest dài hơn, rộng hơn. **Đọc toàn văn một phần (v6, 22/12/2026)**, đọc nguyên văn đến đầu mục 6.1: giai đoạn 2004–2024 với cửa sổ trượt; một tập bốn mã lớn của Mỹ và một tập lấy từ thành phần S&P 500 theo thời điểm, có cả mã đã hủy niêm yết; so FinMem, FinAgent với mua và giữ, các quy tắc chỉ báo, ARIMA, XGBoost và các agent học tăng cường. Trong cửa sổ 2022–2023 mà các bài gốc báo cáo, LLM không thắng đồng đều. Nhận định "phần lớn" dựa trên chín phương pháp bài tự khảo sát, không phải đo trên toàn bộ tài liệu. Kết quả dài hạn (mua và giữ thường tốt bằng hoặc hơn, LLM quá thận trọng khi thị trường tăng và quá mạo hiểm khi giảm) chỉ đọc qua bản tóm tắt, chưa kiểm. | Chương 5: bối cảnh cho kết quả các nhánh LLM không hơn baseline giá đơn giản. Bài cũng xử lý thiên lệch sống sót bằng danh sách thành phần theo thời điểm, gần cách chọn mẫu theo ngày của đề tài. Không trích số liệu dài hạn khi chưa đọc nguyên văn. |
| Gençay (2026), *What survives honest evaluation? Leakage-safe, search-aware assessment of LLM-driven trading strategy discovery*, [arXiv:2608.27734](https://arxiv.org/abs/2608.27734) | Chặn look-ahead bằng cấu trúc và tính tới số lần thử khi báo cáo chiến lược. **Đọc toàn văn một phần (v1, 22/12/2026)**, đọc nguyên văn mục 1–4 và đầu mục 5: agent chỉ hành động qua các công cụ đã đăng ký, đặc trưng nhìn trước có trong danh mục nhưng không được chọn; một bước kiểm tra xác định áp độ trễ công bố cho dữ liệu sự kiện và từ chối kế hoạch vi phạm thay vì sửa; mọi lần thử được ghi sổ để tính Deflated Sharpe Ratio và xác suất overfitting của backtest. Phần tóm tắt bài nói một chiến lược cố tình rò rỉ vẫn qua được cả hai kiểm định thống kê, còn mọi chiến lược do LLM tìm ra đều bị loại. Các số liệu ở mục 6–9 chỉ đọc qua bản tóm tắt, chưa kiểm. Nhận định "kiểm định thống kê không thay được việc chặn bằng cấu trúc" dựa trên một ví dụ cài sẵn, nên là suy luận của bài, không phải kết quả tổng quát. | Chương 2 và chương 5: cùng quan điểm với cổng thời gian (chặn theo ngày công bố, từ chối thay vì sửa) và khóa test đăng ký trước (một giả thuyết đăng ký trước gần như không bị phạt vì số lần thử). |
| Kapoor và Narayanan (2022), *Leakage and the Reproducibility Crisis in ML-based Science*, [arXiv:2207.07048](https://arxiv.org/abs/2207.07048) | Phân loại các kiểu rò rỉ dữ liệu trong nghiên cứu dùng học máy. **Đọc toàn văn một phần (v1, 22/12/2026)**, đọc nguyên văn mục 1–2 (cả bảng phân loại ở mục 2.4): ba nhóm, gồm không tách sạch tập huấn luyện và tập kiểm tra, đặc trưng không hợp lệ (đại diện cho nhãn hoặc không có tại thời điểm dự báo), và tập kiểm tra không đúng phân phối cần xét (trong đó có rò rỉ theo thời gian và các quan sát không độc lập giữa hai tập). Bài khảo sát 20 bài tổng quan ở 17 lĩnh vực, ảnh hưởng tới 329 bài, và đề xuất "model info sheet" để tác giả lập luận cho từng nhóm. Phần nghiên cứu tình huống ở mục 3 trở đi chỉ đọc qua bản tóm tắt. | Chương 1 và chương 3: gọi tên kiểu rò rỉ. Cổng thời gian của đề tài nhắm vào nhóm đặc trưng không có tại thời điểm dự báo và rò rỉ theo thời gian; lấy mẫu theo tháng và đánh giá bootstrap theo khối tháng liên quan tới tính không độc lập. |
| Lopez-Lira và Tang (2023), *Can ChatGPT Forecast Stock Price Movements? Return Predictability and Large Language Models*, [arXiv:2304.07619](https://arxiv.org/abs/2304.07619) | Một trong các bài đầu tiên báo cáo LLM dự báo được lợi suất từ tiêu đề tin. **Đọc toàn văn một phần (v6, 22/12/2026)**, đọc nguyên văn phần tóm tắt, mở đầu và bối cảnh: bản mới mở rộng mẫu tới năm 2024, dùng GPT-4 trên tin đăng sau mốc huấn luyện của model; phần mở đầu nói chiến lược mua-bán theo điểm của tin qua đêm có lợi nhuận dương trước chi phí, khả năng dự báo mạnh hơn ở cổ phiếu nhỏ và tin xấu, mạnh dần theo cỡ model và giảm dần theo thời gian. Dữ liệu, prompt và bảng kết quả chỉ đọc qua bản tóm tắt, chưa kiểm. Trang HTML ghi ngày phiên bản khác ngày trên trang tóm tắt arXiv; cần kiểm lại trước khi trích. | Chương 1: xuất phát điểm của hướng nghiên cứu. Bài chặn look-ahead bằng cách chỉ dùng tin sau mốc huấn luyện, khác cách của đề tài (model có mốc sau giai đoạn test, chặn ở phía bằng chứng). Thị trường Mỹ, model lớn, nên không so trực tiếp số liệu. |
| Cheng và cộng sự (2024), *Dated Data: Tracing Knowledge Cutoffs in Large Language Models*, [arXiv:2403.12958](https://arxiv.org/abs/2403.12958) | Mốc kiến thức thực tế của một model có thể khác mốc được công bố. **Đọc toàn văn một phần (v2, 22/12/2026)**, đọc nguyên văn đến hết phần kết quả và đầu mục 6: bài đo perplexity của model trên các phiên bản theo tháng của trang Wikipedia và bài báo, lấy tháng có perplexity thấp nhất làm "mốc hiệu dụng" (nên hiểu như một phân phối, không phải một điểm). Hai nguyên nhân lệch là khử trùng lặp bỏ sót các bản gần giống nhau, và các bản CommonCrawl mới vẫn chứa nhiều nội dung cũ. Các model xét là model có dữ liệu mở (Pythia, OLMo, LLaMA...), không có Qwen. | Chương 5, giới hạn: mốc công bố của Qwen3 không cho biết chắc model biết gì về giai đoạn test; bài không đo Qwen nên không dùng làm số liệu cho model của đề tài. |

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

- Mới đọc toàn văn một phần năm bài ở mục A và năm bài ở mục B; các mục C–F mới đọc phần tóm tắt.
  Phần kết quả ở cuối các bài mục A và B cần đọc nguyên văn trước khi trích số liệu.
- Chưa có tìm kiếm có hệ thống (nhật ký truy vấn, tiêu chí chọn, sàng lọc), nên khóa luận chưa thể
  viết rằng không có công trình nào tương tự.
- Chưa tìm ở nguồn ngoài arXiv.
