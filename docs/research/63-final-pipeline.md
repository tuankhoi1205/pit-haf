# 63 — Pipeline thực nghiệm cuối v1.0: cổng thời gian, truy xuất và các nhánh

Ngày 28/11/2026. Pipeline này chạy các nhánh của [protocol v1.0](61-final-experiment-protocol.md)
trên dữ liệu của [tài liệu 62](62-final-market-and-publication-evidence.md). Cấu hình
`configs/final_pipeline_v1_0.json` ghim hash của protocol, panel giá, registry ngày công bố
v1.2, công cụ dòng BCTC và hai catalog. Bộ prompt nằm ở `src/pit_haf/research/final_prompts.py`
(`final_prompts_v1.2`); hash của nó được ghi vào mọi run.

```powershell
.\run.ps1 final-statement-tool --build
.\run.ps1 final-pipeline --split development --months 2023-07
.\run.ps1 final-pipeline --replay outputs/final-runs/<run-id>
```

## Cổng thời gian và bằng chứng

| Nguồn | Khi nào được đọc |
|---|---|
| Báo cáo thường niên, BCTC | Chỉ khi registry v1.2 có `available_at` ≤ `decision_at`, kỳ báo cáo không cũ quá 2 năm |
| Tin tức (`news_article`, `issuer_news`) | Từ 00:00 +07:00 ngày kế tiếp sau ngày đăng của nhà cung cấp, trong 120 ngày gần nhất |
| Dòng BCTC | Dòng đã giải của báo cáo năm mới nhất qua cổng có khối BCTC hợp nhất |
| Giá | Bar tới giá đóng cửa phiên quyết định; tỷ số giá trong cửa sổ dùng giá điều chỉnh của vendor |

Truy xuất là BM25 trên đúng tập đã qua cổng, nên văn bản tương lai không lọt vào thống kê
xếp hạng. Mỗi đoạn văn giữ phiên bản, trang và offset để trích dẫn. Nhánh D2 dùng cùng nguồn
của mã đó nhưng không có điều kiện thời gian. Nó chỉ dùng để đo tỷ lệ đoạn văn mà model nhìn
thấy từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày, không phải một dự báo hợp lệ.

## Công cụ dòng BCTC

`final-statement-tool` chạy bộ giải v0.2 đã đóng băng (parser v0.13, bộ định vị v0.2, kiểm
đẳng thức v0.2) trên 75 báo cáo năm có lớp chữ của universe. Kết quả: 21 tài liệu tìm được khối
BCTC hợp nhất hoàn chỉnh, không đẳng thức nào sai, 54 tài liệu không có khối hoàn chỉnh (cả 24
file theo chương của ACB). Khi không có khối, công cụ trả "không có dòng", không đoán số. Độ
phủ thấp này là giới hạn đã biết của bộ giải v0.2.

## Các nhánh

| Nhánh | Bằng chứng | Lượt gọi tối đa |
|---|---|---:|
| Q3 | Lợi suất 20 phiên > 0 thì UP | 0 |
| L0 | Không có bằng chứng | 1 |
| L1 | 5 đoạn văn qua cổng (báo cáo + tin) | 1 |
| D2 | 5 đoạn văn không qua cổng (chẩn đoán) | 1 |
| L2 | Đoạn báo cáo, tin, dòng BCTC, tóm tắt giá → phân tích → quyết định | 2 |
| HAF | Chuyên gia cơ bản (báo cáo + dòng BCTC), tin tức, kỹ thuật → verifier → rủi ro → tổng hợp | 6 |
| A5 | HAF bỏ verifier | 5 |
| A7 | HAF bỏ dòng BCTC ở chuyên gia cơ bản | 6 |

Model là Qwen3:4b qua Ollama với digest đã ghim; digest khác thì run dừng. Cấu hình: ngữ cảnh
4.096, tối đa 512 token đầu ra, temperature 0, seed 42, không thinking, không retry. Đầu ra là JSON
theo lược đồ cố định. Một request trùng hệt request trước trong cùng run sẽ dùng lại phản hồi
đã lưu, và việc dùng lại được ghi cho từng nhánh. Nhờ vậy A5 và A7 không gọi lại các chuyên gia
giống HAF. Verifier của HAF chỉ cho các nhận định được đánh giá `supported` đi tiếp; nhận định
không có đánh giá bị loại.

Mọi nhận định được kiểm bằng quy tắc: ID trích phải nằm trong bằng chứng đã đưa cho model, và
mọi số có từ 3 chữ số trở lên phải có mặt trong bằng chứng được trích. Runner chỉ lọc mẫu có
nhãn hợp lệ (cửa sổ đủ, không có GDKHQ) và không bao giờ đọc giá trị nhãn. Tập test bị từ chối
nếu chưa có `configs/final_test_lock.json` ghi đúng hash cấu hình và bộ prompt. Replay dựng lại
từng mẫu từ dữ liệu đã niêm phong và phản hồi đã lưu, không gọi model.

## Chạy thử trên tập phát triển

Lần chạy thử đầu dùng bộ prompt v1.0 trên 3 mẫu tháng 7/2023 (run `20261128T103057Z-07c56ed2`, 38
lượt gọi, khoảng 12,7 lượt mỗi mẫu). Kết quả cho thấy:
- Cổng thời gian hoạt động: L1 không thấy đoạn văn nào từ tài liệu tương lai, còn D2 thấy 4–5/5
  đoạn từ tài liệu chưa khả dụng hoặc chưa chứng minh được ngày.
- Không có trích dẫn sai ID.
- A5 và A7 dùng lại đúng các lượt gọi trùng của HAF.

Có hai vấn đề:
- Một lượt tổng hợp của A5 dừng vì sinh vượt 512 token. Lược đồ v1.0 cho phép đầu ra dài hơn
  ngân sách token, và vì không retry nên lượt đó bị tính là ABSTAIN do lỗi model.
- Có quyết định trả DOWN nhưng vẫn ghi `abstain_reason`.

Bộ prompt v1.1 (chỉ sửa trên tập phát triển, trước mọi run validation hay test) thu gọn đầu ra:
tối đa 3 nhận định, mỗi nhận định ≤ 200 ký tự, phần tóm tắt ≤ 300 ký tự. Prompt cũng ghi rõ
`abstain_reason` là "none" khi không ABSTAIN. Runner gắn cờ `inconsistent_abstain_reason` khi
model vẫn trả như vậy. Run v1.0 được giữ làm lịch sử. Nó chỉ replay được bằng bản code đã chép
trong chính run đó.

Một run v1.1 trên cả tháng 7/2023 bị ngắt khi phiên làm việc kết thúc, lúc mới xong 5/13 mẫu
(`20261128T104815Z-f1e3833b`). Run này được niêm phong kèm `INTERRUPTED.json` và không dùng cho
kết quả nào. Trong đó có 2/71 lượt verifier bị cắt vì vượt 512 token, do ghi chú cho 7–9 nhận định
quá dài. Bộ prompt v1.2 (chỉ sửa trên tập phát triển) cho verifier xét tối đa 9 nhận định, mỗi ghi
chú ≤ 60 ký tự.

### Tháng 7/2023 với prompt v1.2 (chẩn đoán phát triển, chưa phải kết quả)

Run `20261129T024749Z-36201670` có 12 mẫu (mẫu VNM không có nhãn vì có ngày GDKHQ trong cửa sổ),
đủ 8 nhánh. Có 156 lượt gọi model, cả 156 đều trả JSON đúng lược đồ; trung vị 15 giây mỗi lượt,
khoảng 15 token/giây. Một lượt kéo dài khoảng 14 giờ vì máy ngủ giữa chừng (chế độ giữ máy thức
chỉ chặn ngủ khi rảnh). Lượt đó vẫn trả kết quả hợp lệ, nhưng phải loại khỏi chỉ số độ trễ.

| Nhánh | Coverage | Macro-F1 | Accuracy | Trích dẫn hợp lệ | Nhận định có số không khớp |
|---|---:|---:|---:|---:|---:|
| Q3 | 1,00 | 0,14 | 0,17 | – | – |
| L0 | 0,00 | – | – | – | – |
| L1 | 0,83 | 0,44 | 0,80 | 1,00 | 0,10 |
| D2 (không cổng) | 1,00 | 0,43 | 0,75 | 1,00 | 0,07 |
| L2 | 0,92 | 0,45 | 0,82 | 1,00 | 0,09 |
| HAF | 1,00 | 0,45 | 0,83 | 1,00 | 0,04 |
| A5 | 1,00 | 0,45 | 0,83 | 1,00 | 0,06 |
| A7 | 1,00 | 0,45 | 0,83 | 0,90 | 0,10 |

Trong 12 mẫu có 10 nhãn DOWN. Các nhánh LLM có truy xuất gần như chỉ trả DOWN, nên accuracy cao
nhưng Macro-F1 chỉ khoảng 0,45. Q3 toàn trả UP. Confidence gần như luôn là 0,75, nên ngưỡng
abstention theo confidence có thể ít tác dụng. Đó là những điều cần theo dõi trên cả tập phát
triển, không phải căn cứ để chỉnh prompt theo nhãn. Q4 được fit trên toàn tập phát triển, nên số
trên tháng này là số trong mẫu.

RQ1 trên tháng này: D2 thấy 78% đoạn văn từ tài liệu chưa khả dụng hoặc chưa chứng minh được
ngày, L1 thấy 0%. Một khối tháng không cho khoảng tin cậy có nghĩa, nên con số này chỉ là chẩn
đoán.


## Robustness chỉ với báo cáo

Protocol khóa một robustness chạy lại các nhánh đã chọn mà không có tin tức, vì timestamp tin
tức của nhà cung cấp chưa được xác minh. `configs/final_pipeline_reports_only_v1_0.json` chỉ được
khác cấu hình chính ở hai chỗ: không có loại tin tức nào, và chỉ có các nhánh L1, D2, L2, HAF (đủ
cho RQ1 và RQ2). Runner kiểm điều đó trước khi chạy.

```powershell
.\run.ps1 final-pipeline-reports-only --split development --months 2024-05
.\run.ps1 final-pipeline --replay outputs/final-runs/<run-id>
```

- **Cách chạy:** runner `final_pipeline_reports_only` chạy đúng các bước của pipeline v1.0.
- **Lưu run:** run nằm cùng thư mục `final-runs` với manifest không đổi, nên replay bằng lệnh của
  pipeline chính.
- **Đánh giá:** run này có hash cấu hình khác, nên được đánh giá riêng với các run chính.
- **Tập test:** cần file khóa test ghi hash cấu hình này ở khóa `reports_only_config_sha256`.

Chạy thử với model giả trên 2 mẫu tháng 5/2024: không có đoạn tin tức nào được truy xuất, chuyên
gia tin tức nhận "không có bằng chứng" mà không gọi model, nên HAF dùng 5 lượt gọi.

## Giới hạn

- Thời gian: khoảng 12 giây mỗi lượt gọi khi model đã nạp; khoảng 17 lượt mỗi mẫu sau khi dùng
  lại các lượt gọi trùng.
- Q4 (logistic trên giá) cần fit trên tập phát triển và chọn ngưỡng trên validation, nên được
  tính ở bước đánh giá, không ở runner.
- Ngưỡng abstention theo confidence được chọn trên validation, ở bước đánh giá.
