# Catalog HOSE, decision point và kiểm thử mở rộng

## Mục đích

Mốc này chuyển thử nghiệm từ một vài tài liệu FPT sang toàn bộ lịch sử thành
phần VN30 giai đoạn 2022–2025. Mỗi đầu vào đều có manifest hoặc checksum để có
thể giải thích lại khi bảo vệ. Các bước không dùng danh sách VN30 hiện tại để
suy ngược quá khứ.

## Kết quả đã tạo

| Tầng | Output chính | Kết quả |
|---|---|---:|
| Thành phần chỉ số | `data/universe/vn30_membership_history.csv` | 8 kỳ × 30 mã; hợp 36 mã |
| Giá ngày | `data/market/vn30_price_inventory_2022_2025.csv` | 37 chuỗi × 997 phiên = 36.889 dòng |
| Tài liệu HOSE | `data/documents/hose_vn30_catalog_2022_2025.jsonl` | 13.018 tài liệu |
| Lịch quyết định | `data/experiments/vn30_monthly_decision_points_2022_2025.csv` | 1.410 điểm |
| Pilot FPT + HPG | `data/experiments/pilot_fpt_hpg_retrieval_summary.json` | 94 điểm, 486 tài liệu |
| Audit toàn bộ | `data/experiments/vn30_full_retrieval_summary.json` | 1.410 điểm, 13.018 tài liệu |

Catalog tài liệu gồm 11.289 công bố doanh nghiệp và 1.729 báo cáo tài chính.
Trong dữ liệu trả về từ API HOSE có 23 bản ghi mà tên file hoặc tiêu đề thuộc
mã khác. Pipeline loại các bản ghi này bằng kiểm tra định danh mã và ghi số
lượng loại trong summary; ví dụ danh mục FPT từng chứa một số file VFS.

## Cơ chế tại từng khâu

### 1. Universe động

`pit_haf.data.vn30_universe` kiểm tra mỗi kỳ có đúng 30 mã, ngày công bố không
sau ngày hiệu lực, không có kỳ chồng lấn và không có mã trùng. Khi tạo một điểm
quyết định, hàm `active_members` lấy thành phần có hiệu lực tại đúng ngày đó.

### 2. Market panel

`pit_haf.data.market_panel` tải từng mã vào cache riêng, kiểm tra OHLC, số phiên,
biên thời gian, ngày trùng và SHA-256. Tác vụ có thể chạy tiếp sau khi bị giới
hạn tốc độ. VNINDEX dùng nguồn VCI vì bản KBS ngày 15/05/2023 có giá đóng cửa
nằm ngoài biên low/high.

Inventory vẫn giữ metadata gốc `adjustment_status=unknown` vì API không trả cờ
điều chỉnh. Audit độc lập ở bước kế tiếp đã xác nhận chuỗi dùng giá điều chỉnh
kỹ thuật và sinh nhãn return mà không sửa ngược metadata nguồn; xem
`docs/16-price-adjustment-outcome-labels.md`.

### 3. Catalog tài liệu chính thức

`pit_haf.ingestion.hose_catalog` dùng ba API công khai của HOSE để:

1. đổi mã cổ phiếu thành ID chứng khoán;
2. lấy công bố doanh nghiệp và `postedDate`;
3. lấy metadata báo cáo tài chính, `publishDate`, `createdDate` và URL PDF;
4. lọc giai đoạn 2022–2025 và kiểm tra mã trong tiêu đề hoặc tên file;
5. lưu `available_at`, URL nguồn và hash snapshot.

Với công bố doanh nghiệp, `available_at` bằng `postedDate`. Với file báo cáo,
`available_at` bằng thời điểm muộn hơn giữa `publishDate` và `createdDate`.
Chính sách này tránh giả định một file đã có trước lúc hệ thống HOSE tạo nó.

Catalog hiện lưu metadata, tiêu đề và phần tóm tắt HOSE. URL attachment của
công bố được giữ để tải theo nhu cầu. File PDF chưa được tải hàng loạt; điều này
giữ cho bước thu thập có thể audit trước khi tốn dung lượng và thời gian OCR.

### 4. Decision point

`pit_haf.evaluation.decision_points` chọn phiên cuối mỗi tháng từ lịch VNINDEX.
Bar của phiên `T` chỉ khả dụng lúc 00:00 ngày kế tiếp theo múi giờ Việt Nam.
Lệnh giả định được thực hiện tại giá mở cửa phiên giao dịch kế tiếp. Ba mốc
đánh giá là phiên `T+1`, `T+5` và `T+20`.

Lịch bắt đầu từ tháng 02/2022 vì kỳ cơ cấu đầu tiên trong manifest có hiệu lực
từ 07/02/2022. Có 47 tháng × 30 mã = 1.410 điểm. Ba mươi điểm tháng 12/2025
không có đủ 20 phiên tương lai trong panel, nên chỉ 1.380 điểm đủ cả ba horizon.
Các điểm thiếu tương lai vẫn được ghi và đánh dấu, không bị xóa âm thầm.

### 5. Retrieval pilot và audit toàn bộ

`pit_haf.evaluation.pilot_retrieval` chuyển catalog thành tài liệu không giả lập
và chạy cùng một truy vấn BM25 ở hai chế độ:

- PiT-RAG lọc `available_at <= decision_at` trong SQL trước khi xếp hạng;
- Naive RAG xếp hạng toàn bộ tài liệu, kể cả tài liệu tương lai, để làm ablation.

Pilot FPT + HPG có 94 điểm. PiT-RAG trả bằng chứng tại cả 94 điểm và không có
vi phạm thời gian. Naive RAG đưa tài liệu tương lai vào top-5 tại 76 điểm, tổng
244 kết quả bị leakage.

Audit 36 mã có 1.410 điểm. PiT-RAG có bằng chứng tại toàn bộ điểm và không có
vi phạm thời gian. Naive RAG bị leakage trong top-5 tại 1.143 điểm, tổng 3.456
kết quả. Đây là bằng chứng thực nghiệm cho tác dụng của time gate, chưa phải
kết quả dự báo hoặc lợi nhuận giao dịch.

## Chạy lại

```powershell
.\run.ps1 universe
.\run.ps1 market
.\run.ps1 catalog
.\run.ps1 decisions
.\run.ps1 adjustment-audit
.\run.ps1 labels
.\run.ps1 pilot
.\run.ps1 retrieval-full
.\run.ps1 corpus-select
.\run.ps1 attachments
.\run.ps1 snapshot-manifest
.\run.ps1 snapshot-inventory
.\run.ps1 test
.\run.ps1 lint
```

`market` và `catalog` dùng cache trong `data/cache/`, thư mục này không được đưa
lên Git. Các inventory, catalog chuẩn hóa, decision schedule và summary được
theo dõi để có thể đối chiếu checksum.

## Phạm vi kết luận hiện tại

Kết quả hiện tại chứng minh được bốn điểm: universe tránh survivorship bias;
nguồn tài liệu có mốc thời gian và định danh; decision schedule có thể tái lập;
time gate ngăn tài liệu tương lai ở quy mô toàn bộ VN30 lịch sử.

Kết quả hiện tại chưa chứng minh khả năng sinh lời và chưa đánh giá LLM/agent
trên 1.380 điểm hoàn chỉnh. Corpus PDF đã được chọn và resolve; các việc tiếp
theo là tải theo batch, trích text, sinh dự báo khóa, rồi chạy signal policy và
backtest sau chi phí.
