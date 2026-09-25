# PiT-HAF — Point-in-Time Hybrid Agent Framework cho phân tích cổ phiếu Việt Nam

Đây là mã nguồn và pipeline thực nghiệm cho khóa luận của tôi về **Agentic RAG
Point-in-Time trong phân tích cổ phiếu Việt Nam**. Tôi xây dựng hệ thống để trả
lời một câu hỏi chính: khi chỉ được sử dụng thông tin thực sự đã công bố tại
thời điểm ra quyết định, RAG và các agent kiểm chứng có tạo ra phân tích đáng
tin cậy, có thể truy vết và có giá trị thực nghiệm hay không?

PiT-HAF không được xem là công cụ khuyến nghị đầu tư. Mục tiêu của dự án là đo
lường chất lượng bằng chứng, rò rỉ dữ liệu tương lai, khả năng tái lập và hiệu
quả của tín hiệu sau chi phí giao dịch.

## Bài toán nghiên cứu

Một backtest tài chính có thể cho kết quả quá lạc quan nếu dùng danh sách cổ
phiếu hiện tại, tài liệu công bố sau ngày dự báo hoặc kiến thức tương lai của mô
hình. Tôi xử lý ba nguồn sai lệch này bằng:

- **universe động:** dùng thành phần VN30 đúng theo từng kỳ cơ cấu 2022–2025 để
  hạn chế survivorship bias;
- **time gate:** chỉ cho retrieval và agent đọc tài liệu có
  `available_at <= decision_at`;
- **provenance:** lưu nguồn, thời điểm công bố, SHA-256, evidence ID, prompt và
  output của từng lần phân tích;
- **đối chứng trực tiếp:** chạy Naive RAG và PiT-RAG trên cùng corpus, truy vấn,
  BM25 và top-k để đo phần cải thiện đến từ time gate;
- **kiểm chứng nhiều tầng:** Evidence Verifier kiểm tra quy tắc cứng, Critic
  Agent kiểm tra suy diễn và Prediction Ledger lưu vết append-only.

## Kiến trúc hiện tại

```text
VN30 lịch sử + giá điều chỉnh + tài liệu HOSE
                    |
                    v
        Decision points 2022–2025
                    |
                    v
      Temporal Document Store + BM25
          |                         |
          v                         v
     Naive RAG                  PiT-RAG
   (không time gate)      (available_at <= decision_at)
                                    |
                                    v
                         Single LLM phân tích
                                    |
                                    v
                 Evidence Verifier -> Critic Agent
                                    |
                                    v
                         Prediction Ledger
                                    |
                                    v
                  Signal policy và backtest sau phí
```

Tầng agent hiện đã triển khai một agent phân tích, một verifier deterministic
và một Critic Agent. Signal policy, backtest toàn bộ decision point và các
ablation cuối là phần thực nghiệm tiếp theo; README không coi các phần này là
kết quả đã hoàn thành.

## Dữ liệu và trạng thái thực nghiệm

| Thành phần | Kết quả hiện có |
| --- | --- |
| Universe | 8 kỳ cơ cấu VN30, 240 dòng thành viên, 36 mã duy nhất |
| Giá thị trường | 36 cổ phiếu và VNINDEX, 36.889 dòng giá ngày |
| Decision points | 1.410 điểm theo tháng; 1.380 điểm đủ nhãn 1/5/20 phiên |
| Catalog HOSE | 13.018 metadata tài liệu chính thức |
| Retrieval audit | 1.410/1.410 điểm vượt PiT time gate |
| Naive RAG | Có tài liệu tương lai trong top-5 tại 1.143/1.410 điểm |
| Corpus chọn lọc | 1.577 tài liệu cha, 1.616 attachment, phủ toàn bộ decision point |
| Raw snapshot | 142 file đã tải, 1.474 file đang chờ, 170,88 MiB, không có lỗi |
| Trích PDF | 32 file có text layer, 181 chunk từ 104 trang của 16 mã |
| OCR pilot | CER 15,46%, không đạt quality gate 10%; OCR chunk chưa được đưa vào RAG |

Các con số trên là trạng thái của artifact được lưu trong repository, chưa phải
kết quả cuối của khóa luận. Raw PDF, text trích xuất, cache và ledger cục bộ
không được đưa vào Git; các manifest, summary và hash dùng để tái lập và kiểm
tra dữ liệu.

## Baseline và ablation

Tôi dùng các mốc so sánh sau để tách đóng góp của từng thành phần:

1. **B0 — Buy & Hold:** chuẩn tham chiếu thị trường đơn giản.
2. **B1 — MA Crossover:** chiến lược kỹ thuật, tín hiệu ngày `t` được thực thi
   từ phiên kế tiếp.
3. **Naive RAG:** cùng BM25 và top-k nhưng không có time gate.
4. **PiT-RAG:** chỉ truy xuất bằng chứng đã sẵn có tại decision time.
5. **Single LLM:** mô hình sinh phân tích có citation từ tập evidence PiT.
6. **Verifier + Critic:** chỉ run có Verifier `PASS` và Critic `ACCEPT` mới đủ
   điều kiện chuyển thành tín hiệu.

Outcome hiện được tính từ giá mở cửa phiên kế tiếp đến giá đóng cửa sau horizon
1, 5 hoặc 20 phiên. Phí giao dịch sẽ được áp dụng một lần tại signal
policy/backtest, không trừ trực tiếp vào nhãn lợi suất gộp.

## Cài đặt

Yêu cầu Python 3.11. Tôi dùng `uv` để tạo môi trường và khóa dependency:

```powershell
cd D:\code\KLTN\pit-haf
uv sync --python 3.11
```

Chạy kiểm thử và lint:

```powershell
.\run.ps1 test
.\run.ps1 lint
```

Nếu PowerShell chặn script, có thể dùng Python trong môi trường trực tiếp:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Chạy dashboard

```powershell
.\run.ps1 app
```

Mở <http://localhost:8501>. Dashboard hiện cho phép:

- so sánh Buy & Hold, VNINDEX và MA Crossover;
- truy xuất PiT-RAG và xem đối chứng Naive RAG;
- chạy Single LLM có citation bằng Ollama;
- xem kết quả Evidence Verifier, Critic Agent và trạng thái Prediction Ledger.

Mô hình Ollama mặc định là `qwen3:4b-instruct-2507-q4_K_M`. Trước khi dùng mô
đun Single LLM, cần cài Ollama, tải model và giữ dịch vụ `ollama serve` đang
chạy. Các pipeline dữ liệu, retrieval audit và baseline định lượng không phụ
thuộc Ollama.

## Tái lập pipeline dữ liệu

Các bước được chạy theo thứ tự sau:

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
.\run.ps1 download-plan
.\run.ps1 snapshot-batch
.\run.ps1 snapshot-inventory
.\run.ps1 pdf-extract
.\run.ps1 ocr-pilot
```

`snapshot-batch` có quota và khả năng resume. Mỗi lần chạy tiếp tục từ inventory
đã kiểm chứng, không tải lại file có metadata, kích thước và SHA-256 hợp lệ.

## Cấu trúc repository

```text
app.py                 Dashboard Streamlit
src/pit_haf/data       Universe, giá và Point-in-Time guard
src/pit_haf/ingestion  Catalog, attachment, snapshot, PDF và OCR
src/pit_haf/retrieval  Temporal Document Store và retrieval audit
src/pit_haf/llm        Agent phân tích dùng Ollama
src/pit_haf/agents     Evidence Verifier và Critic Agent
src/pit_haf/audit      Prediction Ledger
src/pit_haf/backtest   Các baseline giao dịch
src/pit_haf/evaluation Decision points, outcome và thí nghiệm retrieval
data                   Manifest, summary và artifact có thể đưa vào Git
docs                   Thiết kế, hợp đồng dữ liệu và báo cáo từng mốc
tests                  Kiểm thử tự động
```

Tài liệu kỹ thuật chính:

- [VN30 universe động](docs/14-vn30-dynamic-universe.md)
- [Catalog HOSE và decision points](docs/15-hose-catalog-decision-points.md)
- [Giá điều chỉnh và outcome labels](docs/16-price-adjustment-outcome-labels.md)
- [Corpus toàn văn chọn lọc](docs/17-selected-fulltext-corpus.md)
- [Trích PDF và OCR quality gate](docs/18-pdf-extraction-audit.md)
- [Prediction Ledger](docs/13-prediction-ledger.md)

## Phần việc tiếp theo

1. Tiếp tục tải attachment theo batch và mở rộng full-text coverage.
2. Cải thiện OCR tiếng Việt hoặc bổ sung bước sửa lỗi có đánh giá thủ công.
3. Sinh dự báo đã khóa cho toàn bộ decision point bằng cấu hình cố định.
4. Chuyển run hợp lệ thành tín hiệu và backtest sau chi phí giao dịch.
5. Chạy ablation, kiểm định độ ổn định và tổng hợp bảng kết quả cho luận văn.

Giới hạn quan trọng hiện tại là 110/142 PDF trong batch đầu cần OCR và quality
gate chưa đạt. Vì vậy tôi chưa dùng các OCR chunk này làm bằng chứng và chưa đưa
ra kết luận về hiệu quả giao dịch của hệ thống hoàn chỉnh.
