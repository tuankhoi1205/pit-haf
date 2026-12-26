# 79. Chẩn đoán runtime: bản chính chạy lại trên Ollama 0.40.24 (chỉ validation)

## Tính chất

Đây là chẩn đoán đã đăng ký ở [tài liệu 66](66-instruct-variant.md) (mục runtime, ngày 18 và 20/12/2026) và chưa chạy
cho tới nay. Tài liệu này ghi cách thực hiện và một phép so sánh thêm, trước lượt gọi model đầu tiên.

- Đây không phải một cải tiến của hệ thống. Nó làm rõ một phép so sánh đã báo.
- Không lời nhắc, cấu hình, model hay kết quả đã khóa nào đổi.
- Chỉ chạy và đọc validation. Development và test không được chạy hay so sánh ở đây; mã từ chối.
- Phép so sánh có đọc nhãn của validation để tính Macro-F1, như các so sánh validation trước.

## Vì sao làm bây giờ

- Thí nghiệm chính chạy trên Ollama 0.40.21, bản Instruct chạy trên 0.40.24. So sánh hai bản ở tài liệu 66 vì thế gộp
  hai yếu tố: model và môi trường chạy.
- [Tài liệu 78](78-rerun-noise.md) cho thấy chạy lại trong cùng bản 0.40.24 gần như cho đúng câu trả lời cũ. Còn giữa
  0.40.21 và 0.40.24, ở nhánh HAF của bản chính trên 29 mẫu validation, 8 hướng dự đoán khác nhau. Yếu tố môi trường
  chạy vì thế không nhỏ, nhưng mới được đo ở một nhánh và 29 mẫu.
- Trước đây chẩn đoán này cần tắt app Ollama đã cài, vì pipeline chính chỉ gọi cổng 11434. Runner mới gửi đúng các
  yêu cầu của pipeline chính tới máy chủ 0.40.24 đóng băng ở cổng 11435, như tài liệu 75 đã làm cho nhánh HAF. App
  Ollama đã cài không bị đụng tới.

## Quy tắc đặt trước

Viết và commit trước khi chạy model.

1. **Giữ nguyên mọi thứ của bản chính:** cấu hình `configs/final_pipeline_v1_0.json`, bộ lời nhắc v1.4, model `qwen3:4b`
   cùng digest. Bốn nhánh L1, D2, L2, HAF. Sáu tháng validation (7 đến 12/2024), đủ 76 mẫu.
2. **Yêu cầu gửi đi là của pipeline chính;** chỉ địa chỉ máy chủ khác. Mỗi run ghi địa chỉ và phiên bản máy chủ, được
   niêm phong và replay.
3. **Mỗi tháng một run, chạy nguội** (model được gỡ khỏi máy chủ ngay trước run), mỗi tháng chạy một lần. Run bị máy
   cắt giữa chừng được giữ nguyên, không niêm phong; tháng đó chạy lại từ đầu và việc này được ghi lại.
4. **Phép so sánh A (đã đăng ký ở tài liệu 66):** run validation đã khóa trên 0.40.21 so với run mới trên 0.40.24, cùng
   mẫu.
   - Với từng nhánh L1, L2, HAF: số mẫu có cùng hướng, phân bố hướng của mỗi bên, và hiệu Macro-F1 (run mới trừ run đã
     khóa) trên các mẫu cả hai cùng trả lời.
   - Khoảng tin cậy 95% bằng bootstrap theo khối tháng, 2.000 lần, seed 20261127; p hai phía, hiệu chỉnh Holm trên ba
     nhánh.
   - Nhánh D2 chỉ báo số mẫu có cùng hướng.
5. **Phép so sánh B (thêm ở đây):** bản Instruct so với bản chính khi cả hai cùng chạy trên 0.40.24, trên validation.
   - Dùng đúng công cụ so sánh của tài liệu 66, với phía bản chính là các run mới.
   - Báo hiệu Macro-F1 (Instruct trừ chính) của L1, L2, HAF, khoảng tin cậy và p sau Holm, đặt cạnh các số validation
     đã báo ở tài liệu 66 (L1 −0,021; L2 +0,079; HAF +0,099).
6. **Cách đọc:**
   - A cho biết mức khác biệt đi cùng việc đổi môi trường chạy. Mức dao động khi chỉ chạy lại đã đo ở tài liệu 78.
   - B cho biết khác biệt giữa hai model trên validation khi môi trường chạy giống nhau. Nếu hiệu số của L2 và HAF vẫn
     cùng dấu và gần các số của tài liệu 66, khác biệt đó khó là do môi trường chạy. Nếu chúng co về quanh 0 hoặc đổi
     dấu, một phần đáng kể của khác biệt đi cùng môi trường chạy.
   - Không có ngưỡng và không có kiểm định cho việc so hai bộ hiệu số; hai bộ số được báo cạnh nhau.
   - Không kết luận nào về tập test. So sánh trên test ở tài liệu 66 giữ nguyên, và test của bản chính không được chạy
     lại trên 0.40.24.
7. **Không kết quả đã khóa nào đổi.** Kết quả ở đây là chẩn đoán trên validation.

## Giới hạn biết trước

- Chỉ validation: 76 mẫu, sáu tháng, nên khoảng tin cậy rộng.
- Đổi bản Ollama là đổi nhiều thứ cùng lúc. Chẩn đoán không cho biết yếu tố nào trong đó gây ra khác biệt.
- Bản 0.40.21 không còn trên máy, nên không chạy lại được phía cũ.
- Chẩn đoán không cho biết phần nào của khác biệt trên test ở tài liệu 66 đi cùng môi trường chạy.
- Một máy, một GPU.

## Kết quả

Chưa chạy.

## Lệnh

```powershell
.\run.ps1 final-runtime-diagnostic --run --months 2024-07 --ollama-url http://127.0.0.1:11435
.\run.ps1 final-runtime-diagnostic --replay <thư mục run>
.\run.ps1 final-runtime-diagnostic --compare --locked-runs <run validation đã khóa> --runs <run mới>
.\run.ps1 final-pipeline-instruct --compare --main-runs <run mới> --runs <run validation của bản Instruct>
```
