# Kiểm chứng giá điều chỉnh và outcome label

## Vì sao phải có bước này

Decision point chỉ khóa câu hỏi “tại thời điểm đó hệ thống được biết gì”. Để
đánh giá dự báo sau này, mỗi decision point còn cần đáp án thực tế ở tương lai.
Nếu dùng giá thô qua ngày chia cổ tức bằng cổ phiếu, mức giảm kỹ thuật có thể bị
hiểu nhầm thành thua lỗ. Vì vậy project không sinh return cho tới khi kiểm chứng
ngữ nghĩa của chuỗi giá.

## Audit giá điều chỉnh

Tài liệu Vnstock mô tả dữ liệu history là **adjusted price** dùng cho biểu đồ kỹ
thuật: [Dữ liệu giao dịch](https://www.vnstocks.com/docs/vnstock-data/du-lieu-giao-dich).
Project không chỉ dựa vào mô tả này mà còn đối chiếu ba sự kiện FPT có nguồn
chính thức:

| Sự kiện | Ngày GDKHQ | Tỷ lệ cổ phiếu | Giảm lý thuyết nếu giá thô | Gap open quan sát |
|---|---:|---:|---:|---:|
| Cổ tức cổ phiếu 2022 | 13/06/2022 | 20% | -16,67% | -3,09% |
| Cổ tức cổ phiếu 2023 | 05/07/2023 | 15% | -13,04% | +0,41% |
| Tăng vốn 2024 | 12/06/2024 | 15% | -13,04% | +1,11% |

Nguồn sự kiện là báo cáo thường niên 2022, báo cáo thường niên 2023 và
[quyết định FPT ngày 03/06/2024](https://fpt.com/-/media/project/fpt-corporation/fpt/ir/information-disclosures/year-report/2024/june/20240603--fpt--cbtt-quyet-dinh-so-75-ve-phuong-an-chi-tra-co-tuc-con-lai-nam-2023-bang-tien-va-phat.pdf).
Các gap quan sát không chứa mức giảm cơ học trên 13%, phù hợp với chuỗi đã được
điều chỉnh. Lệnh tái lập:

```powershell
.\run.ps1 adjustment-audit
```

Input được khóa tại `data/market/price_adjustment_audit_cases.csv`; output
`data/market/price_adjustment_audit_2022_2025.json` lưu giá trước/sau sự kiện,
URL nguồn, kết luận, SHA-256 của input và giới hạn của phép kiểm tra. Outcome
labeler từ chối chạy nếu audit không đạt hoặc thiếu case. Audit cũng khóa hash
của cache giá đã dùng để kiểm tra.

## Hợp đồng sinh nhãn

Với mỗi quyết định ở phiên `t`:

1. quyết định chỉ có hiệu lực từ 00:00 giờ Việt Nam sau phiên `t`;
2. giá vào lệnh là **open của phiên giao dịch kế tiếp**;
3. giá thoát là **adjusted close** ở `t+1`, `t+5` hoặc `t+20` phiên;
4. lợi suất gộp bằng `exit_close / entry_open - 1`;
5. thiếu phiên hoặc thiếu cache được ghi thành trạng thái lỗi, không điền 0.

Lệnh tái lập:

```powershell
.\run.ps1 labels
```

Output `data/experiments/vn30_monthly_outcomes_2022_2025.csv` chứa 1.410 dòng.
Trong đó 1.380 dòng có đủ cả ba nhãn; 30 dòng tháng 12/2025 giữ trạng thái
`INCOMPLETE_FUTURE_WINDOW`. Trước khi đọc giá, chương trình đối chiếu SHA-256
của từng cache với inventory.

Nhãn này chưa trừ phí giao dịch và chưa phải kết quả chiến lược. Backtest sẽ
nhận tín hiệu dự báo, quy tắc vị thế và chi phí ở một tầng riêng để tránh trừ
phí hai lần. Chuỗi điều chỉnh tải sau kỳ nghiên cứu phù hợp cho đáp án ex-post,
nhưng không chứng minh mức giá hồi tố giống hệt dữ liệu có sẵn tại từng ngày
quá khứ; các feature giá dùng để dự báo vẫn phải tránh phụ thuộc vào mức giá
tuyệt đối có thể bị điều chỉnh lại sau sự kiện doanh nghiệp.
