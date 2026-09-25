# PiT-HAF — Dự án khóa luận được phục hồi

Phục hồi ngày 10/09/2026 từ cuộc trò chuyện do chủ dự án cung cấp:
https://chatgpt.com/s/cx_6aa22a7bbaa481918f53df4155f19eb1

## Mở và chạy trên máy này

Mở thư mục chứa README này trong VS Code. Trong PowerShell tại thư mục này:

```powershell
.\run.ps1 test
.\run.ps1 lint
.\run.ps1 universe
.\run.ps1 market
.\run.ps1 catalog
.\run.ps1 decisions
.\run.ps1 pilot
.\run.ps1 app
```

Frontend: http://localhost:8501. Chạy kiểm tra nguồn FPT bằng `.\run.ps1 data`.
Không cần kích hoạt môi trường bằng Activate.ps1; script gọi Python trong `.venv`.

Tải raw snapshot HTML/PDF từ các URL chính thức đã khai báo trong manifest:

```powershell
.\run.ps1 snapshot
```

Nếu PowerShell chặn `run.ps1`, chạy Streamlit trực tiếp:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### Chạy Single LLM trên máy hiện tại

Ollama 0.34.0 được cài tại `D:\code\KLTN\Ollama`; model
`qwen3:4b-instruct-2507-q4_K_M` nằm trong `D:\code\KLTN\ollama-models`.
Sau khi khởi động lại Windows, mở terminal thứ nhất và giữ nó chạy:

```powershell
$env:OLLAMA_MODELS = 'D:\code\KLTN\ollama-models'
& 'D:\code\KLTN\Ollama\ollama.exe' serve
```

Mở terminal thứ hai, chạy Streamlit như trên rồi chọn mô-đun
`Single LLM baseline + Critic Agent`. Hai vai trò gọi cùng model tuần tự. Cấu
hình mặc định dùng 4.096 token để phù hợp VRAM 4 GB của RTX 3050 trên máy này.

Trên máy hiện tại, Python nền 3.11 được đặt trong `.python/` và `.venv` trỏ
vào bản này, nên lệnh chạy không phụ thuộc Python Windows Store trong AppData.
Cả hai thư mục môi trường đều được Git bỏ qua.

Môi trường mới được dựng bằng uv, Python 3.11, với các phiên bản đã xác nhận
trong lịch sử: NumPy 2.2.6, Pandas 2.3.3, Vnstock 4.0.7. `uv.lock` ghi các
dependency của lần phục hồi này, không phải lockfile của máy cũ.
Khi chuyển máy, cài uv rồi chạy `uv sync --python 3.11` tại thư mục dự án.

## Phạm vi phục hồi

- `src/pit_haf/data/vnstock_provider.py`: trích từ bản diff gốc và áp dụng bản sửa ISO8601 cuối.
- `tests/test_vnstock_provider.py`: lấy bộ kiểm thử gốc và bản sửa cuối; có thể khác định dạng sau Ruff.
- `app.py`: dashboard cổ phiếu Việt Nam gồm B0/B1, PiT-RAG và Single LLM có citation.
- `docs/01-market-data.md`: bài hướng dẫn gốc về provider.
- `docs/de-cuong-nghien-cuu-pit-haf.md` và báo cáo đọc paper: tài liệu lịch sử, chưa cập nhật theo hướng Việt Nam cuối cùng.
- `docs/translations/`: khôi phục nội dung Markdown bản dịch; chưa có lại DOCX và các hình gốc.
- `docs/lich-su-khoi-phuc.txt`: bản chép nội dung trao đổi để tra cứu; định dạng có thể bị gộp và chứa các đề xuất cũ.
- `pyproject.toml`, `uv.lock`, `run.ps1`, README và ghi chú tiến độ: tạo lại cho máy này.

Không tìm thấy thư mục cũ `D:\CODE\KLTN\KhoaLuan\pit-haf` trên máy này.
Đây là khôi phục từ nội dung chia sẻ, không phải bản sao ổ đĩa hay lịch sử Git.
Không có lại API key, cache giá, môi trường Poetry và repository thực nghiệm
AI Hedge Fund riêng trên máy cũ. Model Ollama hiện được cài cục bộ ngoài Git.

## Universe VN30 lịch sử

`data/universe/vn30_membership_history.csv` chứa tám kỳ cơ cấu bán niên từ
2022 đến 2025. Mỗi kỳ có đúng 30 mã và hợp lịch sử có 36 mã. Loader
`pit_haf.data.vn30_universe` kiểm tra ngày hiệu lực, nguồn, trùng lặp và cho
phép lấy đúng thành phần đang hoạt động tại từng ngày. Xem
`docs/14-vn30-dynamic-universe.md`.

## Bộ dữ liệu đánh giá VN30 2022–2025

Pipeline nghiên cứu hiện chạy theo thứ tự:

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

- Universe: 8 kỳ cơ cấu, 240 dòng thành viên và 36 mã duy nhất.
- Market panel: 36 cổ phiếu cùng VNINDEX, 36.889 dòng giá ngày.
- HOSE catalog: 13.018 tài liệu metadata chính thức gồm 11.289 công bố và
  1.729 báo cáo tài chính. Catalog loại 23 bản ghi bị gán nhầm mã.
- Decision schedule: 1.410 điểm quyết định tháng; 1.380 điểm có đủ tương lai
  cho cả ba horizon 1/5/20 phiên.
- Price adjustment audit: ba sự kiện quyền FPT 2022–2024 đều xác nhận chuỗi
  Vnstock/KBS liên tục qua ngày không hưởng quyền, phù hợp tài liệu nhà cung cấp
  rằng OHLCV lịch sử là giá điều chỉnh kỹ thuật.
- Outcome labels: 1.380/1.410 điểm đã có lợi suất gộp 1/5/20 phiên theo công
  thức `adjusted close / next-session adjusted open - 1`; 30 điểm tháng 12/2025
  được giữ trạng thái thiếu tương lai và không điền 0.
- Pilot FPT + HPG: 94 điểm quyết định, 486 tài liệu, không có bằng chứng tương
  lai trong PiT retrieval. Naive RAG bị leakage tại 76/94 điểm.
- Full retrieval audit: 1.410/1.410 điểm vượt time gate; Naive RAG bị leakage
  trong top-5 tại 1.143 điểm.
- Corpus chọn lọc: 1.577 tài liệu phủ 36 mã và 1.410/1.410 decision point;
  resolver HOSE chuyển chúng thành 1.616 attachment có URL file chính thức.
- Download plan: 700 attachment từng được PiT top-5 dùng được ưu tiên theo số
  decision point tham chiếu; 916 báo cáo tài chính cốt lõi còn lại ở tier 2.
- Raw snapshot: batch đầu tải 136 PDF mới và tái sử dụng 6 PDF pilot sau khi
  kiểm tra metadata/hash; inventory hiện ghi 142 `captured`, 1.474 `pending`,
  không có lỗi (170,88 MiB).
- PDF extraction: 32/142 file có text layer, tạo 181 chunk từ 104 trang cho 16
  mã; 110 file scan được đưa vào OCR queue và chưa được dùng làm bằng chứng.
- OCR pilot: 3 tài liệu/14 trang tạo 22 chunk thử nghiệm nhưng CER tiếng Việt
  là 15,46%, không vượt quality gate 10%; chunk OCR vẫn bị chặn khỏi RAG.

Các con số, chính sách thời gian, đường dẫn output và giới hạn của dữ liệu được
ghi tại `docs/15-hose-catalog-decision-points.md`. Catalog metadata đã được
chuyển thành corpus chọn lọc, attachment manifest và inventory; xem
`docs/17-selected-fulltext-corpus.md`.

Audit trích PDF, chính sách loại file scan và OCR queue được ghi tại
`docs/18-pdf-extraction-audit.md`.

Kiểm chứng giá điều chỉnh và hợp đồng outcome được ghi tại
`docs/16-price-adjustment-outcome-labels.md`. Outcome hiện là nhãn gộp, chưa trừ
phí giao dịch; phí chỉ được áp dụng một lần ở signal policy/backtest.

## Mốc nghiên cứu cần tiếp tục

Hướng mới nhất: Point-in-Time Agentic-RAG hỗ trợ phân tích cổ phiếu Việt Nam.
Đánh giá chất lượng bằng chứng, rò rỉ thời gian và khả năng tái lập; hiệu quả
giao dịch là một khía cạnh đánh giá, không phải cam kết sinh lời.

Đã có tầng tải/chuẩn hóa dữ liệu. `session_date` chưa phải `available_at`;
lọc ngày chưa bảo đảm Point-in-Time và không loại bỏ kiến thức tương lai của LLM.

Hiện đã có provider, Point-in-Time Guard cho giá ngày, B0 Buy & Hold/VNINDEX,
B1 MA Crossover và Temporal Document Store với Time-gated Retrieval. Chế độ
PiT-RAG trong dashboard dùng manifest gồm ba bản tóm tắt đã đối chiếu với nguồn
FPT chính thức năm 2024, kèm URL, bằng chứng ngày công bố và content hash. Chế
độ Single LLM dùng Ollama, ép JSON Schema và chỉ chấp nhận citation thuộc tập
bằng chứng đã vượt qua PiT gate. Pipeline raw snapshot tải HTML/PDF chính thức,
lưu bytes theo SHA-256 và tạo retrieval record bất biến cho từng lần thu thập.
Dashboard ưu tiên trích thân bài HTML thành các chunk có `available_at`, kiểm
tra lại raw hash rồi mới đưa chunk vào Temporal Document Store.
Chế độ PiT-RAG hiển thị thêm đối chứng Naive RAG dùng cùng BM25 nhưng bỏ time
gate, nhờ đó đo trực tiếp số chunk tương lai lọt vào top-k.
Single LLM được nối với Evidence Verifier deterministic để kiểm tra lại citation
ID, ranh giới thời gian, số liệu và mức khớp từ khóa trước khi dùng kết quả.
Critic Agent sau đó đọc lại đúng evidence của run ban đầu và trả
`ACCEPT/REVISE/REJECT` cùng các finding có citation về suy diễn thiếu bằng
chứng, mâu thuẫn, rủi ro bị bỏ sót hoặc confidence quá cao.
Mỗi dự báo khóa chân trời mặc định năm phiên và được ghi vào Prediction Ledger
SQLite theo transaction append-only. Ledger lưu đầy đủ hai prompt/output,
retrieval, verifier và Critic; trigger chặn sửa/xóa và chuỗi SHA-256 phát hiện
record bị can thiệp. Dữ liệu ledger cục bộ nằm trong `data/ledger/` và không đưa
vào Git.

Thứ tự tiếp tục: tải theo batch có quota và trích text PDF → sinh dự báo khóa
theo decision point → signal policy/backtest sau chi phí → ablation và thí
nghiệm khóa → luận văn.

Mỗi bước nên kèm input/output, kiểm thử lỗi và phần tự giải thích khi bảo vệ,
theo mong muốn học từng module trong cuộc trò chuyện gốc.
