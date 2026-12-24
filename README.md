# PiT-HAF

Đồ án nghiên cứu **Point-in-Time Hierarchical Agentic Framework** hỗ trợ phân
tích cổ phiếu Việt Nam bằng bằng chứng có thể truy nguyên. Hệ thống hiện có
kho tài liệu, cổng thời gian, pipeline HAF phân cấp (ba chuyên gia, bước kiểm
chứng, kiểm soát rủi ro, tổng hợp), các nhánh so sánh và đối soát trích dẫn.
Thực nghiệm đã chạy trên 13 mã, tập test là 12 tháng năm 2025. Dự án dùng LLM
có sẵn, không huấn luyện một LLM mới.

**Kết quả chính trên test:** cổng thời gian chặn được 32,9% đoạn trích lẽ ra chưa
được dùng; HAF **chưa dự báo được giá** (balanced accuracy 0,431, chưa hơn một
agent). Xem [kết quả đầy đủ](docs/research/64-final-evaluation.md). Đây là dự án
nghiên cứu, không phải khuyến nghị đầu tư.

**Backend:** FastAPI · **Frontend:** React + Vite · **LLM local:** Ollama/Qwen3:4b.

[Luồng bằng chứng theo vai trò](docs/research/46-bounded-evidence-workflow.md) ·
[Protocol thực nghiệm cuối v1.0](docs/research/61-final-experiment-protocol.md) ·
[Bộ giải BCTC v0.2 và nhóm giữ lại](docs/research/60-statement-resolver-v02.md) ·
[Probe nhất quán kế toán trên 75 PDF](docs/research/59-statement-identity-probe.md) ·
[Định vị BCTC và giải chỉ tiêu VAS](docs/research/58-concept-statement-resolution.md) ·
[Chốt kiểm tra và màn hình từng câu](docs/research/57-guarded-cell-review.md) ·
[Chẩn đoán thứ tự ô](docs/research/56-cell-order-diagnostic.md) ·
[Bản thảo Chương 1](docs/thesis/chapter-1-introduction.md) ·
[Bản thảo Chương 2](docs/thesis/chapter-2-architecture.md) ·
[Bản thảo Chương 3](docs/thesis/chapter-3-data-and-implementation.md) ·
[Bản thảo Chương 4](docs/thesis/chapter-4-development-validation.md) ·
[Bản thảo Chương 5](docs/thesis/chapter-5-final-experiment.md) ·
[Chọn ô từ context đã kiểm](docs/research/55-prepared-cell-selection.md) ·
[Tiêu đề theo vùng bảng](docs/research/54-panel-caption-pages.md) ·
[Bảng có phạm vi cùng trang](docs/research/53-qualified-table-pages.md) ·
[Chọn PDF đọc được](docs/research/52-readable-document-selection.md) ·
[Độ phủ chuẩn bị ô PDF trên 24 câu](docs/research/51-structured-preparation-coverage.md) ·
[Phân tích ô PDF trên web](docs/research/50-structured-analysis-ui.md) ·
[Worker chọn ô PDF](docs/research/49-structured-financial-worker.md) ·
[Trích dẫn đủ năm/đơn vị](docs/research/48-qualified-financial-quotes.md) ·
[Truy xuất theo chỉ tiêu/chủ thể](docs/research/47-scoped-workflow-retrieval.md) ·
[Thành phần phí và thuế](docs/research/45-execution-cost-components.md) ·
[Bộ giá ứng viên và cách ly](docs/research/44-observed-price-panel.md) ·
[Hồ sơ bất đồng giá](docs/research/43-price-conflict-dossiers.md) ·
[Giá gốc SSI/VNDIRECT](docs/research/42-dual-trade-price-audit.md) ·
[Đối chiếu cơ sở giá](docs/research/41-price-basis-witnesses.md) ·
[Danh mục sự kiện 2021–2024](docs/research/40-event-catalog.md) ·
[Thực thi giả lập có cổ tức/cổ phiếu thưởng](docs/research/39-corporate-execution.md) ·
[Sổ cổ tức và cổ phiếu thưởng](docs/research/38-corporate-action-ledger.md) ·
[Đối soát lịch thanh toán](docs/research/37-settlement-calendar-audit.md) ·
[Thanh toán theo thời điểm](docs/research/36-timestamp-settlement.md) ·
[Đối soát VNINDEX](docs/research/35-index-vendor-crosscheck.md) ·
[Snapshot giá 2021–2024](docs/research/34-market-price-snapshots.md) ·
[Backtest giả lập](docs/research/33-synthetic-execution-engine.md) ·
[Phiếu đối chiếu OCR](docs/research/32-ocr-source-review.md) ·
[Tiến độ 29/10/2026](docs/research/27-progress-20261029.md) ·
[Hồ sơ nghiên cứu](docs/research/README.md) ·
[Đáp án và đối chiếu 24 câu](docs/research/development-source-audit-v0.1.md)

## 1. Yêu cầu trên máy mới

Hướng dẫn dưới đây dành cho **Windows và PowerShell**, chạy tại thư mục gốc
repository. Các artifact dữ liệu hiện được tạo trên Windows.

| Thành phần | Yêu cầu |
|---|---|
| Git | Clone repository; tài khoản cần được cấp quyền nếu repository private |
| Python | 3.11 hoặc 3.12; hướng dẫn sử dụng 3.12 |
| uv | Cài dependency Python theo `uv.lock` |
| Node.js | 22.12+ hoặc 24 |
| pnpm | 11.25.0 |
| Ollama | Cần khi chạy trích xuất/báo cáo mới; không bắt buộc để xem PDF và kết quả đã lưu |
| Dữ liệu local | Tải riêng từ Google Drive ở mục 3 |

Trang cài đặt: [Git](https://git-scm.com/downloads),
[Python](https://www.python.org/downloads/),
[uv](https://docs.astral.sh/uv/getting-started/installation/),
[Node.js](https://nodejs.org/en/download), [Ollama](https://ollama.com/download).

## 2. Clone và cài thư viện

```powershell
git clone https://github.com/tuankhoi1205/pit-haf.git
cd pit-haf

$env:UV_PROJECT_ENVIRONMENT = ".venv312"
uv sync --locked --dev --python 3.12

npm install --global pnpm@11.25.0
.\run.ps1 frontend-install
.\run.ps1 frontend-build
```

Nếu đã clone, chạy `git pull --ff-only` trong repository trước khi cài/build.
Bỏ qua lệnh cài pnpm nếu đã có đúng phiên bản. `run.ps1` gọi trực tiếp Python
trong `.venv312`, hoặc `.venv` nếu không có `.venv312`; không cần activate môi
trường. Không sao chép môi trường Python hay `node_modules` từ máy khác.
Giữ `uv.lock` và `frontend/pnpm-lock.yaml` để cài đúng dependency của dự án.
Giữ `.gitattributes` khi clone: một số cấu hình lịch sử được ghim checksum
theo byte CRLF, các cấu hình khác theo LF. Không tự đổi xuống dòng hoặc
format lại JSON đã có checksum.

OCR là tùy chọn, chỉ cần nếu muốn đọc PDF dạng ảnh:

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv312"
uv sync --locked --dev --extra ocr --python 3.12
.\run.ps1 ocr-preview --setup-models
```

Wheel `tesserocr` đã gồm Tesseract; không cần cài chương trình riêng trên
Windows x64 có wheel phù hợp. Lệnh setup tải hai bộ nhận diện vie/eng từ
revision chính thức và kiểm SHA-256, vào `data/cache/ocr/`. Khi chạy OCR,
PDF được xử lý local và không tự tải model. Xem
[cài đặt upstream](https://github.com/sirfz/tesserocr#installation).

## 3. Tải dữ liệu từ Google Drive

**[Mở thư mục dữ liệu PiT-HAF trên Google Drive](https://drive.google.com/drive/folders/1YIutetuTH-COMZjgbIAand0mwg3hiBr4?usp=sharing)**

Mã nguồn, cấu hình, data card và checksum được lưu trên GitHub. PDF, bài báo,
SQLite catalog và các artifact chạy local nằm trên Drive, nên **chỉ clone
repository chưa có đủ dữ liệu để dùng kho tài liệu và bộ 24 câu**.
Chủ dự án đang tải dữ liệu lên thư mục này ngày 23/10/2026; cần đợi các phần
liên quan hoàn tất. Nếu Drive yêu cầu quyền truy cập, liên hệ chủ dự án để
được cấp quyền xem/tải. Repository và Drive có quyền truy cập riêng.

Tải đủ các thư mục hoặc file nén tương ứng, giải nén/copy **vào thư mục gốc
`pit-haf`**, giữ nguyên cấu trúc sau:

```text
pit-haf/
├── README.md
├── run.ps1
├── frontend/
├── src/
├── data/
│   ├── development/                    # metadata, cấu hình và đối chiếu từ Git
│   └── cache/
│       └── evidence/
│           ├── registry.sqlite3
│           └── blobs/
│               └── <2 ký tự hash>/<SHA-256>
└── outputs/
    ├── milestone-1/
    │   └── data-pilot/
    │       └── 20261018-corpus-v0.5-scale-curated/
    │           ├── summary.json
    │           ├── pages.jsonl
    │           ├── catalog.json
    │           └── catalog.sqlite3
    ├── development-cases/
    │   └── 20261019T030531Z-8ef1bf33/     # giữ toàn bộ thư mục
    ├── development-batches/
    │   └── 20261022T030940Z-22f948f0/    # giữ toàn bộ thư mục
    └── company-reports/
        └── <run_id>/                   # giữ các bản chạy từ Drive
```

| Thư mục cần tải | Dùng để làm gì |
|---|---|
| `data/cache/evidence/` | Raw PDF/bài viết theo hash và registry phiên bản |
| `outputs/milestone-1/data-pilot/20261018-corpus-v0.5-scale-curated/` | Corpus hiện hành, văn bản từng trang và chỉ mục tìm kiếm |
| `outputs/development-cases/` | 24 câu hỏi với các đoạn bằng chứng cố định |
| `outputs/development-batches/` | Manifest, trạng thái và liên kết các lượt chạy |
| `outputs/company-reports/` | Câu trả lời gốc, request/response, nguồn và checksum của từng lượt |
| `outputs/table-evidence/` | Lượt đọc ô bảng, locator và context; tải thêm nếu cần xem lịch sử bảng |

`data/cache/datasets/` chứa CSV gốc để tái nhập/mở rộng corpus, không bắt buộc
cho giao diện nếu đã có đầy đủ snapshot hiện hành. Nếu Drive có
`outputs/llm-pilot/` và `outputs/quote-replay/`, có thể copy thêm để xem các
chỉ số pilot cũ; đây là các artifact riêng với batch 24 câu.

`outputs/table-reviews/reviews.sqlite3` được tạo khi bạn lưu đánh giá ô bảng
đầu tiên, không bắt buộc để khởi động ứng dụng. Đây là lịch sử duyệt tại máy,
cần sao lưu riêng nếu muốn chuyển sang máy khác; dừng backend trước khi copy
file. Có thể tải lịch sử JSON của từng lượt ngay trên giao diện. JSON hiện
dùng để đối chiếu/lưu trữ, chưa có chức năng nhập lại.

Các đường dẫn trong `.gitignore` vẫn cần giữ: Git bỏ qua chúng khi push,
nhưng ứng dụng đọc được file đã tải về. `data/development/` trong repository
chứa metadata/checksum; dữ liệu nguồn đã ghim ở `outputs/development-cases/`
là phần cần khôi phục thêm từ Drive. Giữ nguyên tên thư mục và tên file hash.
Tránh giải nén thành `pit-haf/pit-haf-data/data/...` hoặc `data/data/cache/...`.

Kiểm tra nhanh các file bắt buộc:

```powershell
Test-Path .\data\cache\evidence\registry.sqlite3
Test-Path .\outputs\milestone-1\data-pilot\20261018-corpus-v0.5-scale-curated\catalog.sqlite3
Test-Path .\outputs\development-cases\20261019T030531Z-8ef1bf33\cases.jsonl
Test-Path .\outputs\development-batches\20261022T030940Z-22f948f0\manifest.json
```

Cả bốn lệnh cần trả `True`. Khi đã tải đủ, kiểm tra sâu bản đối chiếu 24 câu,
checksum, nguồn PDF và đầu ra gốc bằng:

```powershell
.\.venv312\Scripts\python.exe -X utf8 -m pit_haf.research.source_audit
```

Lệnh này đọc dữ liệu đã lưu, không gọi model và không tạo nhãn người duyệt.
Không dùng `--publish` để sửa lỗi thiếu file/checksum; hãy tải lại đúng file
hoặc phần dữ liệu còn thiếu từ Drive.

## 4. Chạy ứng dụng

```powershell
.\run.ps1 app
```

Mở **[http://localhost:8501](http://localhost:8501)**. Backend phục vụ frontend
đã build và API trên cùng cổng, chỉ lắng nghe `127.0.0.1`. API docs:
[http://localhost:8501/api/docs](http://localhost:8501/api/docs).

- **Kho bằng chứng:** duyệt/lọc tài liệu, xem trang và mở PDF đã lưu.
- **Phân tích tài liệu:** đặt câu hỏi, tìm bằng chứng và lập báo cáo doanh nghiệp.
- **Câu hỏi và kết quả kiểm tra AI:** xem 24 câu, trạng thái lần chạy và mở
  **Đáp án và đối chiếu nguồn** dưới từng câu.
- **Tạo đáp án tham chiếu:** ghi nhận kiểm tra của người dùng; tách khỏi đáp án
  do trợ lý soạn.
- **Đối chiếu ô bảng với PDF:** đọc bảng, mở lượt đã lưu và chọn vùng chỉ tiêu,
  số, năm, đơn vị trên PDF; mặc định không gọi AI, chưa tạo facts đã duyệt.
- **Dự báo HAF:** xem dự đoán đã khóa của từng mã và tháng cạnh kết quả thật,
  từ bằng chứng, nhận định của từng chuyên gia, bước kiểm chứng tới quyết định
  cuối. Chỉ đọc bản lưu và kiểm SHA-256 từng tệp, không gọi model; cần có
  `outputs/final-runs`, `outputs/final-evaluations-v11` và
  `outputs/final-market-panels` trên máy.
- **Dữ liệu thị trường:** lấy OHLCV qua provider; cần kết nối Internet.

Không cần chạy lại pilot, thu thập dữ liệu hoặc inference để mở ứng dụng và
xem các kết quả đã lưu. Nếu đã có server cũ, dừng server bằng `Ctrl+C` tại
terminal của server rồi chạy lại sau khi cập nhật mã/build frontend.

### Bật Ollama khi cần sinh báo cáo mới

Cài Ollama trên chính máy chạy backend, mở Ollama rồi thực hiện:

```powershell
ollama pull qwen3:4b
ollama list
```

Nếu chưa có dịch vụ lắng nghe ở `localhost:11434`, chạy `ollama serve` trong
terminal riêng. Nếu cổng đã được Ollama sử dụng thì giữ dịch vụ đang chạy.
Trên giao diện, chọn **Kiểm tra Ollama** trước khi chạy báo cáo mới.
Model được tải riêng trên từng máy; không nằm trong gói dữ liệu Drive.

## 5. Phát triển và kiểm tra

```powershell
.\run.ps1 test
.\run.ps1 lint
.\run.ps1 doctor
.\run.ps1 pit-demo
```

`test`, `lint` và `pit-demo` chạy offline. `pit-demo` sử dụng ví dụ giả định.
`doctor` lưu chẩn đoán môi trường/Ollama ở `outputs/preflight/`, không tải model
hoặc chạy inference. Lượt kiểm tra local gần nhất đạt **1.462 test** và lint.
Frontend giữ bản build đã kiểm tra ở mốc OCR, không đổi trong mốc luồng
bằng chứng theo vai trò. Đây là kiểm thử phần mềm, không phải độ chính xác tài chính
hoặc kết quả GitHub Actions. CI test/lint được cấu hình tại
[offline-checks.yml](.github/workflows/offline-checks.yml).

Khi sửa giao diện, chạy backend bằng `app` ở terminal thứ nhất và lệnh sau ở
terminal thứ hai:

```powershell
.\run.ps1 frontend-dev
```

Mở địa chỉ Vite hiển thị trên terminal, thường là `http://localhost:5173`;
`/api` được proxy về backend 8501. Chạy lại `frontend-build` để cập nhật giao
diện được phục vụ tại 8501. Streamlit cũ được giữ qua `run.ps1 streamlit` trên
cổng 8502; giao diện chính là React.

| Lệnh bổ sung | Chức năng |
|---|---|
| `.\run.ps1 company-report --ticker HPG --query "lợi nhuận năm 2024"` | Chạy báo cáo mới qua model local |
| `.\run.ps1 agent-workflow --build --ticker FPT --query "Doanh thu năm 2024 của FPT"` | Điều phối đọc báo cáo/tin, giới hạn hai lượt sinh; lưu memo, kiểm trích dẫn và trace |
| `.\run.ps1 agent-workflow --replay outputs/agent-workflows/<run-id>` | Replay offline từ context và raw model đã lưu, không gọi model mới |
| `.\run.ps1 scoped-agent-workflow --build --ticker FPT --query "Doanh thu năm 2024 của FPT"` | Truy xuất PDF theo chỉ tiêu/năm, kiểm primary ticker và tên dễ nhầm trước worker |
| `.\run.ps1 scoped-agent-workflow --replay outputs/scoped-agent-workflows/<run-id>` | Replay nguồn PDF trích lại, policy chủ thể và raw model, không gọi model mới |
| `.\run.ps1 qualified-agent-workflow --build --ticker FPT --query "Doanh thu năm 2024 của FPT"` | Profile một claim tài chính, quote liền mạch có năm/đơn vị; giữ các kiểm số cũ |
| `.\run.ps1 qualified-agent-workflow --replay outputs/qualified-agent-workflows/<run-id>` | Replay prompt/qualifier mới, source và raw model; không inference lại |
| `.\run.ps1 structured-worker --build --source-workflow outputs/qualified-agent-workflows/<run-id>` | Chọn một ô PDF từ context đã ghim, giữ năm/đơn vị/phạm vi và năm locator; ứng viên chưa duyệt |
| `.\run.ps1 structured-worker --replay outputs/structured-workers/<run-id>` | Replay workflow nguồn, raw PDF và selector; fact xác nhận vẫn bị chặn |
| `.\run.ps1 structured-coverage --build` | Kiểm bước lấy nguồn/dựng ô trên 24 câu, tách câu gốc và câu có phạm vi năm; không gọi LLM |
| `.\run.ps1 structured-coverage --replay outputs/structured-coverage/<run-id>` | Tính lại gateway, xếp hạng và ô từ PDF gốc, giữ nguyên lượt đã lưu |
| `.\run.ps1 readable-coverage --build` | Thử policy chọn PDF có lớp chữ đọc được trên cùng 24 câu/baseline; không LLM/OCR |
| `.\run.ps1 readable-coverage --replay outputs/readable-coverage/<run-id>` | Tính lại mẫu trang, lựa chọn PDF, ranking và bảng; giữ baseline |
| `.\run.ps1 qualified-table-coverage --build` | Chọn trang có tiêu đề phạm vi, tách header/cột đơn vị bằng parser v0.10 trên cùng PDF đã ghim |
| `.\run.ps1 qualified-table-coverage --replay outputs/qualified-table-coverage/<run-id>` | Tính lại trang/bảng/context từ raw PDF; giữ cả hồi quy và không gọi model |
| `.\run.ps1 panel-caption-coverage --build` | Kiểm tiêu đề theo tọa độ từng vùng bảng trên cùng baseline; không model/OCR |
| `.\run.ps1 panel-caption-coverage --replay outputs/panel-caption-coverage/<run-id>` | Tính lại geometry/ranking/context, giữ baseline và lượt thử dở |
| `.\run.ps1 prepared-cell-selection --build` | Replay nguồn chuẩn bị v0.11 rồi chọn tối đa một mã ô mỗi câu bằng Qwen local; cần duyệt độc lập |
| `.\run.ps1 prepared-cell-selection --replay outputs/prepared-cell-selections/<run-id>` | Tính lại nguồn/prompt/ngân sách/kết quả từ PDF và response đã lưu; không gọi model |
| `.\run.ps1 cell-order-diagnostic --build` | Control và hai phép đảo context/ID trên bằng chứng đã ghim; không đổi trường số hoặc locator |
| `.\run.ps1 cell-order-diagnostic --replay outputs/cell-order-diagnostics/<run-id>` | Tính lại mapping, prompt và lựa chọn theo cell/version gốc từ response đã lưu |
| `.\run.ps1 guarded-cell-review --build` | Replay nguồn và kiểm độ ổn định, loại báo cáo, nhãn chỉ tiêu; không gọi model hoặc tạo fact |
| `.\run.ps1 guarded-cell-review --replay outputs/guarded-cell-reviews/<run-id>` | Tái tính toàn bộ chốt kiểm tra và nguồn PDF từ bản lưu; không inference mới |
| `.\run.ps1 concept-cell-review --build` | Định vị bộ BCTC hợp nhất bằng tiêu đề vùng bảng, parser v0.12 và giải chỉ tiêu VAS chung có kiểm đẳng thức; không gọi model |
| `.\run.ps1 concept-cell-review --replay outputs/concept-cell-reviews/<run-id>` | Tính lại trang, ô, chỉ tiêu và đẳng thức từ PDF gốc/catalog đã ghim; so khớp toàn bộ archive |
| `.\run.ps1 statement-probe --build` | Chạy quy tắc v0.1 đã khóa trên mẫu PDF đăng ký trước (không dùng để viết quy tắc), đo độ phủ và đẳng thức kế toán; không cần nhãn, không gọi model |
| `.\run.ps1 statement-probe --replay outputs/statement-probes/<run-id>` | Tính lại mẫu, trang, dòng và đẳng thức từ PDF gốc/catalog đã ghim |
| `.\run.ps1 statement-probe-v02 --build` | Quy tắc v0.2 đã khóa trên cùng mẫu, báo cáo riêng nhóm phát triển, nhóm mã giữ lại và hồi quy 2024; không gọi model |
| `.\run.ps1 statement-probe-v02 --replay outputs/statement-probes-v02/<run-id>` | Tính lại toàn bộ từ PDF gốc/catalog và so với run v0.1 đã niêm phong |
| `.\run.ps1 final-market --capture` | Thu nguyên byte giá VNDIRECT 13 mã + VNINDEX và sự kiện quyền Vietcap cho protocol v1.0; một GET/nguồn, không retry |
| `.\run.ps1 final-market --build <capture-run-id>` | Dựng lịch phiên, ngày GDKHQ (hợp ba nhân chứng) và nhãn 5 phiên cho 390 mẫu khung từ capture đã niêm phong |
| `.\run.ps1 publication-evidence --capture` | Thu tin công bố Vietcap và trang danh sách của HPG/PNJ/TCB làm bằng chứng ngày công bố |
| `.\run.ps1 publication-evidence --build <capture-run-id>` | Ghép bằng chứng với từng phiên bản báo cáo trong corpus; khả dụng từ ngày kế tiếp hoặc cách ly |
| `.\run.ps1 publication-evidence-v11 --build <capture-run-id>` | v1.1: thêm bản ghi CMS của ACB, danh sách BIDV và corpus bổ sung ngân hàng; đọc capture v1.0 qua code v1.0 |
| `.\run.ps1 publication-evidence-v12 --build` | v1.2: đọc thêm ngày cuối tiêu đề danh sách TCB, dựng lại từ capture đã niêm phong, không gửi request; bản dùng cho run cuối |
| `.\run.ps1 final-statement-tool --build` | Chạy bộ giải dòng BCTC v0.2 đã đóng băng trên 75 báo cáo năm của universe; không gọi model |
| `.\run.ps1 final-pipeline --split development --months 2023-07` | Chạy các nhánh Q3/L0/L1/D2/L2/HAF/A5/A7 qua cổng thời gian; lưu nguyên văn mọi phản hồi; tập test bị khóa |
| `.\run.ps1 final-pipeline --replay outputs/final-runs/<run-id>` | Dựng lại từng mẫu từ dữ liệu đã niêm phong và phản hồi đã lưu, không gọi model |
| `.\run.ps1 final-pipeline-reports-only --split development --months 2024-05` | Robustness đã khóa: L1/D2/L2/HAF chỉ với báo cáo, không tin tức; replay bằng `final-pipeline --replay`; tập test cần khóa riêng |
| `.\run.ps1 final-pipeline-thinking --split development --months 2024-05` | Thí nghiệm đăng ký thứ hai: L1/D2/L2/HAF với suy luận của model được bật, cùng prompt v1.4. Đã dừng ở lượt thử runtime (xem tài liệu 65); lệnh còn dùng để replay run thử |
| `.\run.ps1 final-pipeline-instruct --split development --months 2024-05` | Thí nghiệm đăng ký bổ sung: L1/D2/L2/HAF với model Qwen3-4B-Instruct-2507, cùng prompt và thiết lập v1.4; có khóa test riêng (`--lock-check`, `--lock-write`), đánh giá riêng (`--evaluate`) và so với run chính (`--compare`) |
| `.\run.ps1 final-evaluation --runs <run-id>[,<run-id>]` | Đọc nhãn, tính chỉ số từng nhánh, Q4 logistic (fit phát triển, ngưỡng validation), bootstrap theo khối tháng và Holm; test cần khóa |
| `.\run.ps1 final-evaluation-v11 --runs <run-id>[,<run-id>]` | Endpoint chính của v1.0 cộng chỉ số phụ: danh mục long-only có phí, Q0/Q2, Brier/ECE, độ trễ p50/p95, ngưỡng abstention chọn trên validation, horizon 1 và 20 phiên |
| `.\run.ps1 final-claim-labels --draw` | Kiểm lại mẫu test 30/149 đã rút trước cho nhãn người RQ3; `--export` xuất bảng chấm ẩn nhánh từ các run test đã khóa, `--score` chấm bảng do chủ dự án điền |
| `.\run.ps1 final-test-lock --check --validation-runs <run-id>[,<run-id>]` | Kiểm điều kiện mở test: run validation phủ đủ mẫu với đúng cấu hình và prompt, các cấu hình phụ khớp; `--write` ghi file khóa một lần, không ghi đè |
| `.\run.ps1 company-report --ticker HPG --query "lợi nhuận năm 2024" --retrieval-profile financial_sections_v0.3` | Dùng truy xuất mục báo cáo/bảng số liệu đang thử nghiệm |
| `.\run.ps1 retrieval-study` | Tạo chẩn đoán truy xuất riêng cho 24 câu, không inference hoặc thay bộ case gốc |
| `.\run.ps1 table-evidence --ticker HPG --query "lợi nhuận năm 2024"` | Trích ô bảng kèm locator nguồn, chưa gọi model hoặc xác nhận facts |
| `.\run.ps1 table-evidence --ticker HPG --query "lợi nhuận năm 2024" --model` | Một lượt Qwen chọn mã ô; ứng viên vẫn cần người duyệt |
| `.\run.ps1 table-evidence --ticker BID --query "lợi nhuận năm 2024" --profile table_cells_v0.5` | Parser mới cho một tập con tiêu đề/nhãn bảng, chưa gọi model |
| `.\run.ps1 table-evidence --ticker BID --query "lợi nhuận năm 2024" --profile table_cells_v0.6` | Lọc theo cụm chỉ tiêu, gộp ô trùng và giữ các vị trí nguồn; chưa gọi model |
| `.\run.ps1 table-evidence --ticker ACB --query "lợi nhuận năm 2024" --profile table_cells_v0.7` | Đọc lại lớp chữ PDF trước truy xuất; thử nghiệm chậm hơn, chưa gọi model/OCR |
| `.\run.ps1 table-evidence --ticker VCB --query "lợi nhuận năm 2024" --profile table_cells_v0.8` | Thêm kiểm tra tiêu đề cột năm, bỏ trang khác kỳ hoặc thiếu tiêu đề; chưa gọi model |
| `.\run.ps1 development-evaluate --evaluate-only --batch-id 20261022T030940Z-22f948f0` | Đánh giá lại batch đã lưu, không inference |
| `.\run.ps1 development-evaluate` | Chạy inference mới cho 24 case; cần Ollama và có thể tốn thời gian |
| `.\run.ps1 pilot-data --extract-existing` | Trích lại từ raw snapshot đã lưu; dùng khi phát triển dữ liệu |

Giữ bộ case và kết quả gốc khi xem lại batch đã công bố; tạo pack mới chỉ khi
chủ ý thay đổi nguồn/cấu hình phát triển. Mẫu tham chiếu và checksum không
thay thế các file nguồn trong gói Drive.

Trên giao diện báo cáo doanh nghiệp có tùy chọn **Cách tìm bằng chứng** mới.
Profile tài chính vẫn ở chế độ thử nghiệm: chẩn đoán chuỗi nguồn cải thiện,
nhưng cả ba lượt Qwen thử mới đều bị chặn. Chưa chứng minh tăng độ chính xác,
nên luồng theo từ khóa vẫn là mặc định. Xem
[kết quả và giới hạn thử nghiệm](docs/research/18-financial-section-retrieval.md).

Lớp bảng bổ sung locator riêng cho chỉ tiêu, ô số, cột năm, đơn vị và phạm vi.
Phần **Đối chiếu ô bảng với PDF** trên frontend cho phép chọn ô để tô vị trí
nguồn, mở lịch sử hoặc đọc bảng mới. Frontend/API hiện dùng profile thử nghiệm
v0.6, mặc định không gọi model: lọc theo cụm chỉ tiêu, gộp cùng nhãn/năm/số khi
đủ đơn vị và phạm vi, giữ toàn bộ vị trí nguồn để đổi bằng **Vị trí nguồn của
nhóm ô**. Nhóm cùng nhãn nhưng khác số được giữ để kiểm tra và bị chặn khi AI
chọn. CLI vẫn mặc định v0.4 để giữ hành vi cũ; truyền profile rõ ràng để thử v0.6.
Đây là ứng viên chưa duyệt, chưa phải bộ số liệu chuẩn hóa hoặc kết quả accuracy.
Xem [kết quả và giới hạn v0.6](docs/research/21-cell-relevance-and-grouping.md),
[giao diện v0.5](docs/research/20-table-source-viewer.md) và
[lịch sử v0.4](docs/research/19-table-cell-evidence.md).

Ngay dưới các phần bằng chứng của ô có **Duyệt vị trí nguồn đang chọn**:
ghi người duyệt, kết luận và chỉ tiêu diễn giải, đối chiếu đủ năm mục rồi lưu.
Mỗi lần sửa hoặc rút xác nhận tạo phiên bản riêng; vị trí trùng không được xác
nhận theo. Đánh giá là người dùng tự khai báo, chưa tự trở thành nhãn độc lập,
đầu vào model hay dữ liệu backtest. Xem
[quy trình duyệt và giới hạn](docs/research/22-table-location-reviews.md).

Tùy chọn **Đọc lại lớp chữ PDF · thử nghiệm** bật profile v0.7; mặc định vẫn
tắt. Bản này đọc raw PDF lại bằng pdfplumber, không sửa corpus hoặc ký hiệu
font bằng phép thay chuỗi. Lượt thử tìm được hai ô ứng viên cho ACB, nhưng
VCB mất context và FPT vượt giới hạn 400 trang, nên chưa thay mặc định v0.6.
MWG vẫn cần OCR. Xem [kết quả đầy đủ và giới hạn](docs/research/23-alternate-pdf-text.md).

Khi bật lớp chữ thử nghiệm, **Cách chọn trang thử nghiệm** cho phép chọn v0.7
hoặc **Lớp chữ + kiểm tra cột năm · v0.8**. V0.8 loại được trang trình bày lại
2023 ở VCB và có 5 ô gợi ý, gồm 2 ô tóm tắt chưa rõ phạm vi. Giao diện hiển
thị đơn vị từng dòng và lý do loại trang theo năm. Mặc định vẫn v0.6; các ô
mới chưa là facts được duyệt. Xem [kết quả và giới hạn v0.8](docs/research/24-annual-table-page-gate.md).

Nút **Xem tài liệu phù hợp** liệt kê PDF đúng doanh nghiệp/năm và cho chọn
**Tài liệu dùng để đọc bảng**. Nếu tổng số trang vượt 400 ở v0.7/v0.8, chọn
một bản trong giới hạn trước khi đọc. Không tự chọn tài liệu hoặc tăng ngân
sách; lựa chọn được lưu cùng run và vẫn phải qua gateway PiT. Với hai bản
FPT 2024, từng bản 213 trang đã chạy được, nhưng chưa tạo được ô đủ điều kiện
ở lượt thử này. Kết quả rỗng có lý do dừng và link trang PDF để kiểm tra.
Xem [chọn tài liệu và thử nghiệm FPT](docs/research/25-table-document-scope.md).

Tùy chọn **Kiểm tra cột năm và đơn vị · v0.9** bổ sung locator VND theo
từng cột năm hoặc dòng khai báo Đơn vị. Lượt thử FPT tiếng Việt có 4 ô
lợi nhuận chưa duyệt, giữ nguyên chuỗi số và nguồn; không suy hệ số hay
đổi giá trị sang triệu/tỷ. Các bản trước vẫn mở lại được. Xem
[đơn vị theo cột năm](docs/research/26-table-currency-units.md) và
[phần đã có/các bước còn lại](docs/research/27-progress-20261029.md).

Phần **OCR trang PDF · thử nghiệm** nằm dưới bộ chọn tài liệu. Chọn riêng
một PDF, nhập tối đa bốn số trang rồi OCR, hoặc mở lượt đã lưu. Có tìm
chữ, điểm nhận dạng từng từ và vùng tô trên ảnh từ PDF; có cả lỗi trong
lịch sử. OCR chưa sửa corpus, chưa đi vào câu trả lời hoặc facts đã duyệt.
Thử nghiệm MWG mới nhận 509 từ trên bốn trang nhưng còn lỗi chữ/số rõ rệt.
Xem [kết quả, cách dùng và giới hạn OCR](docs/research/28-local-ocr-preview.md).

Có thêm tùy chọn **Khoanh vùng OCR một trang**, hiển thị vùng đã chạy và
hộp từ trên ảnh toàn trang. Trên 24 ô mẫu MWG do trợ lý chép từ ảnh,
bản v0.2 khớp 24 chuỗi so với 14 ở v0.1; cả nhánh v0.2 toàn trang cũng
đạt 24/24, chưa chứng minh lợi ích riêng của crop. Đây là chẩn đoán phát
triển, chưa là nhãn độc lập hoặc số liệu đã duyệt. Xem
[phép thử OCR vùng và giới hạn](docs/research/29-ocr-region-numeric-diagnostic.md).

Trong kết quả OCR đã lưu, mở **Ô số OCR và thông tin đi kèm** để chọn từng
ô và tô riêng nguồn chỉ tiêu, giá trị, đơn vị trên PDF. Kỳ hoặc phạm vi
chưa đọc rõ được ghi là thiếu; không suy năm từ tên báo cáo hoặc lấy
mảnh số bị tách làm cả giá trị. Đây là ô ứng viên chưa duyệt, chưa đi
vào câu trả lời. Xem [liên kết ngữ cảnh OCR](docs/research/30-ocr-cell-context.md).

Có thêm cách liên kết **Theo vị trí và nhãn xuống dòng · v0.2** và chọn
riêng một lượt OCR vùng hẹp để bổ sung tiêu đề trên cùng trang. Mỗi từ
giữ nguồn OCR riêng; vùng bổ sung không được ghi đè số. Trên mẫu MWG,
cách này đã đọc được tiêu đề cột tương đối; trang đầu có thêm kỳ tài
chính và phạm vi hợp nhất, nhưng vẫn còn ô/nhãn lỗi và chưa xác nhận năm
cho từng số. Xem [kết quả và cách dùng](docs/research/31-ocr-header-spatial-links.md).

Mở **Ghi kết quả đối chiếu ô số** để lưu bản chép đã kiểm tra, lý do sửa
và lịch sử riêng cho từng ô OCR. Xác nhận cần đủ nguồn, kiểm năm mục và
tự nhập năm theo locator; thiếu phạm vi/kỳ thì vẫn bị chặn. Có export
JSON và phát hiện phiếu cũ khi lưu. Đây là khai báo của người đối chiếu
local, chưa là nhãn độc lập và chưa đưa vào câu trả lời hoặc backtest.
Phiếu nằm trong `outputs/ocr-reviews/reviews.sqlite3`, ngoài Git; không
tạo database chỉ vì mở xem. Xem [quy trình và giới hạn](docs/research/32-ocr-source-review.md).

### Luồng bằng chứng theo vai trò

`agent-workflow` có backend fundamental/news chạy tuần tự bằng cùng
Ollama local. Technical/peer chưa có backend được báo unavailable.
Context được kiểm trước inference, claim bị từ chối giữ trong memo,
bước tổng hợp chỉ nhận claim qua kiểm tra trích dẫn/số. Tối đa hai lượt
sinh, không retry ẩn; có trace và replay từ raw response.

Smoke trên corpus thật: strict từ chối và không gọi model; chế độ khám
phá gọi hai lần nhưng năm claim đều bị chặn. Chưa có semantic accuracy,
dự báo hoặc Full PiT-HAF; luồng hiện chạy qua CLI. Xem
[hành vi, kết quả và giới hạn](docs/research/46-bounded-evidence-workflow.md).

`scoped-agent-workflow` bổ sung truy xuất PDF theo chỉ tiêu/tiêu đề năm
và kiểm tên chủ thể cho FPT, HPG, VCB. Tin cần primary ticker và tên
phù hợp; các tên FPT Retail/FPT Shop, Long Châu hoặc VCBS đã quan sát
bị chặn. Đây là heuristic phát triển, chưa xác nhận đúng ngữ nghĩa
của từng claim. Xem [cách chạy và giới hạn](docs/research/47-scoped-workflow-retrieval.md).

`qualified-agent-workflow` bổ sung profile một claim tài chính VND
trong một năm. Quote phải tự chứa năm/đơn vị và dòng số; bộ kiểm số
cũ giữ nguyên. Kiểm tra thang đơn vị và phạm vi được nêu vẫn chưa
chứng minh số thuộc đúng cột năm hoặc đúng ngữ nghĩa. Xem
[hành vi và cách dùng](docs/research/48-qualified-financial-quotes.md).

`structured-worker` là nhánh CLI đọc ô PDF từ workflow qualified đã
niêm phong. Model chỉ chọn một mã ô; chuỗi số và năm/đơn vị/phạm vi
lấy từ parser cùng các locator riêng. Kết quả là ứng viên chưa duyệt,
`verified_facts=[]`. Luồng web được nối bằng API điều phối bên ngoài. Worker có ngân
sách riêng một lượt sinh, tối đa ba lượt nếu dựng mới cả workflow
nguồn. Xem [hành vi và pilot](docs/research/49-structured-financial-worker.md).

Trên web, mở **Phân tích tài liệu → Phân tích theo ô PDF** để chạy
workflow và worker trong một thao tác, hoặc mở kết quả đã lưu. Có
ảnh PDF và các nút tô vị trí chỉ tiêu/số/năm/đơn vị/phạm vi. Lịch sử
giữ cả lượt dừng/lỗi; runtime nguồn chưa rõ sẽ dừng trước worker.
Fact xác nhận vẫn 0. Xem [cách dùng và kiểm tra](docs/research/50-structured-analysis-ui.md).

`structured-coverage` kiểm bước chuẩn bị trên toàn bộ 24 câu development
ở cả mode hiện tại và PiT strict. Câu gốc và bản bổ sung năm báo cáo từ
metadata được đếm riêng; không dùng đáp án/tham chiếu và không gọi LLM.
Có ô đủ trường chưa đồng nghĩa trả lời đúng. Xem
[cách chạy và giới hạn](docs/research/51-structured-preparation-coverage.md).

Nhánh thử nghiệm `readable-coverage` kiểm lớp chữ trên mẫu trang trước
khi chọn PDF. Với HPG, nhánh lấy được đoạn từ báo cáo thường niên thay
cho hai BCTC không đọc được chữ; ô còn thiếu locator phạm vi nên chưa
được đưa vào model. Nhánh này có budget preflight riêng, chưa thay
luồng web hoặc tạo fact. Xem [policy và đối chiếu](docs/research/52-readable-document-selection.md).

Nhánh `qualified-table-coverage` thử page gate có tiêu đề phạm vi cùng
trang và parser v0.10. Trên dạng câu hỏi có phạm vi năm, số câu có ô
ứng viên tăng 7 → 9/24; HPG thêm ba câu, VCB-assets mất ứng viên. Chưa
thay luồng web hoặc xác nhận semantic accuracy. Xem
[kết quả và hồi quy](docs/research/53-qualified-table-pages.md).

Nhánh `panel-caption-coverage` kiểm tiêu đề theo từng vùng bảng và
đơn vị theo cột năm bằng parser v0.11. Dạng câu hỏi bổ sung năm có
ứng viên cho 10/24 câu; phục hồi VCB-assets với sáu ô và giữ các
trường hợp HPG đã hỗ trợ. Trợ lý đã kiểm ảnh nguồn một ứng viên VCB;
đây là QA hình học, chưa xác nhận đáp án đúng hoặc thay luồng web.
Xem [cơ chế, kết quả và các lượt QA không đạt](docs/research/54-panel-caption-pages.md).

Nhánh CLI `prepared-cell-selection` đưa context này vào worker Qwen chọn
ID ô. Runner kiểm lại nguồn từ PDF gốc, dùng tối đa một lượt sinh
mỗi câu và dừng các câu sau khi timeout hoặc digest đổi. Câu thiếu
context không gọi model. Lựa chọn giữ đủ locator và trạng thái cần
duyệt độc lập; số liệu lấy nguyên từ context đã kiểm. Lượt phát triển
chọn 10 ứng viên trên 24 câu hiện tại và bỏ qua 14 câu thiếu context;
24 lượt strict không gọi model. Chưa có tỷ lệ trả lời đúng. Xem
[ngân sách và replay](docs/research/55-prepared-cell-selection.md).

Nhánh `cell-order-diagnostic` chạy control, đảo danh sách giữ mã và
đảo danh sách gán lại mã, để phân biệt ID hiển thị với ô bằng chứng.
Context một ô không gọi hai probe trùng lặp. So sánh dựa trên
cell/version gốc; giữ cùng ô chưa chứng minh đáp án đúng. Xem
[thiết kế và kết quả](docs/research/56-cell-order-diagnostic.md).

Nhánh `guarded-cell-review` dùng các phép thử thứ tự đã lưu để chặn lựa
chọn thiếu ổn định hoặc chưa thể kiểm tra, đồng thời đối chiếu loại báo
cáo và nhãn chỉ tiêu trên đúng vùng bảng PDF. Chốt kiểm tra không sửa
số liệu hoặc biến lựa chọn thành fact đã duyệt. Trong tab **Phân tích**,
mục **Kiểm tra độ tin cậy của ô được chọn** hiển thị câu hỏi, ô đã chọn,
tiêu đề vùng bảng và lý do chặn. Màn hình đọc báo cáo được đăng ký tại
`data/development/guarded-review-v0.1/manifest.json`; cần khôi phục archive
local tương ứng từ bản dữ liệu để xem chi tiết trên máy khác. Xem
[quy tắc, replay và giới hạn](docs/research/57-guarded-cell-review.md).

Nhánh `concept-cell-review` xử lý nguyên nhân thiếu nguồn và chọn sai chỉ
tiêu ở tầng nguồn: parser v0.12 đọc header theo từng vùng bảng, cột ngày,
cột “Mã số” và nhãn ngắt dòng; bộ định vị chỉ nhận trang có tiêu đề riêng
của vùng bảng; danh mục chỉ tiêu VAS chung chọn dòng tổng bằng mã số và nhãn,
rồi kiểm đẳng thức như tổng tài sản bằng tổng nguồn vốn. Không gọi model,
không tạo fact đã duyệt; strict vẫn 0 vì gateway chưa giao tài liệu. Xem
[thiết kế, kết quả development và giới hạn](docs/research/58-concept-statement-resolution.md).

Nhánh `statement-probe` kiểm cùng quy tắc trên 75 PDF của 12 mã chưa dùng để
viết quy tắc: 14 tài liệu tìm được đủ bộ BCTC hợp nhất, 30 đẳng thức kế toán
đạt và 0 sai, nhưng độ phủ còn thấp. Phân tích lỗi và giới hạn ở
[tài liệu 59](docs/research/59-statement-identity-probe.md).

Bản v0.2 (`statement-probe-v02`) sửa lỗi đơn vị “động/đồng”, header “Số cuối năm/
Năm nay”, nhãn tổng phụ lệch dòng và công thức in mở rộng mẫu. Nhóm phát triển
tăng từ 8 lên 23/43 tài liệu, nhóm mã giữ lại chỉ từ 6 lên 9/32; không đẳng thức
nào sai. Xem [tài liệu 60](docs/research/60-statement-resolver-v02.md).

Dữ liệu cho protocol cuối (`final-market`, `publication-evidence`): 768 phiên giá
một vendor, 73 ngày GDKHQ, 379/390 mẫu có nhãn 5 phiên; 152/181 phiên bản báo cáo có
bằng chứng ngày công bố; v1.1 bổ sung 27 báo cáo thường niên ACB/BIDV FY2022–FY2023 và
nâng lên 179/208; v1.2 sửa quy tắc đọc ngày của TCB, còn 205/208. Xem [tài liệu 62](docs/research/62-final-market-and-publication-evidence.md).

Pipeline cuối (`final-pipeline`) chạy các nhánh của protocol qua cổng thời gian, với prompt
đóng băng và phản hồi model lưu nguyên văn. Xem [tài liệu 63](docs/research/63-final-pipeline.md).

### Backtest giả lập

Đã có động cơ thực thi long-only/cash để kiểm tra độ trễ phiên, phí,
slippage, lô, thanh toán và sổ danh mục bằng dữ liệu tự tạo:

```powershell
.\run.ps1 backtest-synthetic --demo
.\run.ps1 backtest-synthetic --demo --baseline Q0
.\run.ps1 backtest-synthetic --demo --baseline Q1 --rebalance-every 2
```

Kết quả JSON/CSV và nguồn/config/hash nằm ở `outputs/backtest-synthetic/`.
Dùng `--replay <thư mục run>` để tái tính. Không cần Ollama hoặc tải giá.
Q0/Q1 mới có cơ chế tạo lịch trên kịch bản giả lập; chưa là kết quả của
hai baseline nghiên cứu. Runner chưa nhận giá thị trường, chưa xác minh
lịch/điều chỉnh giá/quy tắc thực thi sàn hoặc chạy đủ năm baseline.
Xem [quy tắc, kiểm chứng và giới hạn](docs/research/33-synthetic-execution-engine.md).

Phiên bản có thời điểm thanh toán riêng:

```powershell
.\run.ps1 backtest-timed --demo
.\run.ps1 backtest-timed --demo --baseline Q1 --rebalance-every 2
.\run.ps1 backtest-timed --replay outputs/backtest-timed-synthetic/<run-id>
```

Tách lịch giao dịch/lịch thanh toán và giờ khả dụng của tiền/cổ phiếu;
tài sản về buổi trưa chưa được dùng lúc mở cửa. Có ledger sự kiện,
`settlement_schedule.csv`, `settlement_events.csv` và replay offline.
Giữ nguyên protocol giả lập cũ. Đây là mô hình kiểm tra kế toán, lịch
HOSE/VSDC và thời điểm tài khoản khách hàng vẫn cần xác minh trước khi
dùng giá thật. Xem [thanh toán theo thời điểm](docs/research/36-timestamp-settlement.md).

Phiên bản tích hợp quyền nhận cổ tức/cổ phiếu vào tiền, vị thế và NAV:

```powershell
.\run.ps1 backtest-corporate --demo
.\run.ps1 backtest-corporate --demo --baseline Q0
.\run.ps1 backtest-corporate --demo --baseline Q1 --rebalance-every 2
.\run.ps1 backtest-corporate --replay outputs/backtest-corporate-synthetic/<run-id>
```

Quyền được xác định từ lượng nắm giữ ngay trước lệnh mở cửa ngày quyền
theo quy tắc giả lập được khai báo. Quyền chờ về có trong NAV và exposure;
tiền/cổ phiếu chỉ dùng được sau thời điểm khả dụng, receipt áp dụng một lần.
Xuất thêm sổ quyền, receipt và lượng được hưởng để replay offline.
Không nhận feed giá thật hoặc book sự kiện VSDC còn thiếu điều kiện.
Xem [quy tắc, phép tính tay và giới hạn](docs/research/39-corporate-execution.md).

### Snapshot giá thị trường

Tính riêng thành phần phí môi giới và thuế bán, có nguồn/phạm vi:

```powershell
pwsh -NoProfile -File scripts/capture-execution-costs.ps1
.\run.ps1 execution-costs --build --sources-run <run-nguồn-phí-thuế> --panel-run <run-panel>
.\run.ps1 execution-costs --replay outputs/execution-cost-audits/<run-id>
```

Profile minh họa gói SSI cho nhóm tài khoản cụ thể, chỉ chọn một ngày
để kiểm phép tính; chưa gán mức phí cho toàn 2021–2024. Tách phí/thuế,
chặn nghĩa vụ cổ tức còn/chưa rõ và giá cách ly. Có 11 probe, năm tính
được thành phần, sáu blocked; `all_in_cost` vẫn chưa xác định. Không
tạo lệnh/lợi suất hoặc nâng điều kiện thực thi của panel.
Xem [nguồn và giới hạn](docs/research/45-execution-cost-components.md).

Chuẩn bị panel OHLCV một nguồn và kiểm tra cửa sổ lịch sử:

```powershell
.\run.ps1 price-panel --build --conflict-run <run-hồ-sơ-bất-đồng>
.\run.ps1 price-panel --replay outputs/price-panels/<run-id>
```

Policy cố định VNDIRECT, giữ đủ **2.994 dòng** và cách ly ba dòng có
bất đồng OHLCV; 82 case vẫn unresolved. Không điền/bỏ phiên, trộn nguồn
hoặc sửa giá. Cửa sổ 1–60 phiên quan sát chặn thiếu lịch sử/cách ly;
các cửa sổ sạch dùng để kiểm tra hồi cứu. Toàn bộ đầu vào thực thi vẫn
bị chặn do thiếu known-at, lịch/quyền/giờ broker và quy tắc chi phí.
Build/replay chạy offline, không tạo lệnh hoặc lợi suất backtest.
Xem [policy, kết quả và giới hạn](docs/research/44-observed-price-panel.md).

Điều tra từng bất đồng bằng ngữ cảnh nguồn và feed CafeF bổ sung:

```powershell
pwsh -NoProfile -File scripts/capture-price-conflicts.ps1
.\run.ps1 price-conflicts --build --sources-run <run-nguồn-CafeF> --trade-run <run-đối-chiếu-hai-nguồn>
.\run.ps1 price-conflicts --replay outputs/price-conflict-audits/<run-id>
```

Đã có hồ sơ đủ **82 trường hợp**, kèm 146 ngữ cảnh vendor/phiên và
47 dòng CafeF. CafeF đồng thuận VNDIRECT ở hai open và một volume bị
tranh chấp; 64/67 tham chiếu SSI bất đồng cũng không khớp phép tính
`close − change` trong chính phản hồi. Đây là bằng chứng chẩn đoán,
chưa tự chọn nguồn hoặc sửa giá; cả 82 case vẫn chờ xác nhận.
Xem [kết quả và giới hạn](docs/research/43-price-conflict-dossiers.md).

Tải và đối chiếu trường giá gốc/điều chỉnh của SSI và VNDIRECT:

```powershell
pwsh -NoProfile -File scripts/capture-trade-prices.ps1
.\run.ps1 trade-prices --build --sources-run <run-nguồn-giá> --witness-run <run-đối-chiếu-SSI>
.\run.ps1 trade-prices --replay outputs/trade-price-audits/<run-id>
```

Hiện có **998 phiên/mã/nguồn** cho FPT, HPG, VCB trong 2021–2024,
5.988 dòng theo vendor. Hai anchor FPT/HPG khớp cả hai nguồn mới; còn
82 giá trị bất đồng trên 73 phiên theo mã, chủ yếu giá tham chiếu/trần/sàn,
cùng 2 open và 1 volume. Giữ toàn bộ sai khác, chưa chọn giá chuẩn hoặc
nối thực thi giá thật. Capture cần PowerShell 7.2+ và mạng, không key;
build/replay chạy offline. Xem [ánh xạ trường và giới hạn](docs/research/42-dual-trade-price-audit.md).

Đối chiếu snapshot với giá tham chiếu trong tài liệu của tổ chức phát hành
chứng quyền:

```powershell
pwsh -NoProfile -File scripts/capture-price-witnesses.ps1
.\run.ps1 price-witness --build --sources-run <run-nguồn-SSI> --market-run <run-KBS> --catalog-run <run-danh-mục>
.\run.ps1 price-witness --replay outputs/price-witness-audits/<run-id>
```

Hai mốc FPT/HPG hiện không khớp giá tham chiếu chưa điều chỉnh do SSI nêu.
Chưa xác định recipe/factor của KBS; giữ `adjustment_status=unknown`, không
tự nhân hệ số khôi phục giá hoặc nối chuỗi này vào thực thi giá gốc.
Capture cần PowerShell 7.2+ và mạng; build/replay dùng dependency local,
không gọi LLM. Xem [nguồn, giả định và giới hạn](docs/research/41-price-basis-witnesses.md).

Danh mục sự kiện DIV/ISS và đối soát với các thông báo VSDC đã ghim:

```powershell
pwsh -NoProfile -File scripts/capture-event-catalog.ps1
.\run.ps1 event-catalog --build --sources-run <run-danh-mục> --corporate-run 20261106T071034Z-aa43ce9a
.\run.ps1 event-catalog --replay outputs/event-catalogs/<run-id>
```

Capture gọi API công khai của Vietcap, không cần Vnstock/Ollama hoặc API key;
cần PowerShell 7.2+. Build/replay chạy offline với archive nguồn và dependency
của audit quyền. Hiện có **29 bản ghi** cho FPT/HPG/VCB, gồm 20 ứng viên đối
soát cổ tức/cổ phiếu thưởng và 9 ESOP/phát hành khác được giữ riêng, chặn khỏi
phân phối cho người nắm giữ. Ngày ex-date là quan sát của provider; chưa xác
nhận lịch sử đầy đủ hoặc cho phép thực thi giá thật.
Xem [nguồn, điều kiện và kiểm chứng](docs/research/40-event-catalog.md).

Sổ quyền nhận cổ tức/cổ phiếu và đối soát các sự kiện nguồn:

```powershell
.\run.ps1 corporate-actions --demo
.\run.ps1 corporate-actions --audit --sources-run <run-nguồn-quyền> --market-run <run-giá>
.\run.ps1 corporate-actions --replay outputs/corporate-actions/<run-id>
```

Demo kiểm kế toán tiền phải thu, thuế giả lập, cổ phiếu chờ giao dịch
và phần lẻ. Audit giữ ba sự kiện mẫu FPT/HPG/VCB có locator nguồn và
bất đồng ngày HPG; chưa tạo entitlement thật hoặc điều chỉnh giá.
Audit cần thêm blob BCTC HPG đã ghim để replay bất đồng nguồn; demo
không cần dữ liệu/Ollama. Xem [phạm vi và nguồn](docs/research/38-corporate-action-ledger.md).

Đối soát ngày giá với thông báo thanh toán VSD/VSDC:

```powershell
.\run.ps1 calendar-audit --build --sources-run <run-nguồn> --market-run <run-giá>
.\run.ps1 calendar-audit --replay outputs/calendar-audits/<run-id>
```

Ba mã FPT/HPG/VCB khớp toàn bộ **998 ngày** với lịch ứng viên 2021–2024,
có giữ bản gốc/sửa đổi và cặp ngày T+2 qua đầu năm 2025. Chưa xác minh
đầy đủ lịch HOSE hoặc giờ tài sản về tài khoản; chưa nối vào thực thi.
Build/replay cần archive nguồn và snapshot giá local. Capture nguồn mới
cần PowerShell 7.2+; xem [nguồn, lệnh và giới hạn](docs/research/37-settlement-calendar-audit.md).

```powershell
.\run.ps1 market-snapshot --capture
.\run.ps1 market-snapshot --replay outputs/market-snapshots/<run-id>
```

Capture cần Internet, mặc định bốn nguồn FPT/HPG/VCB/VNINDEX giai đoạn
2021–2024. Lưu raw HTTP, normalized JSON, CSV, nguồn/hash và quality report
ở `outputs/market-snapshots/`, ngoài Git. Replay không tải lại dữ liệu.
Không cần Ollama hoặc cài thêm thư viện.

Mốc đã lưu có **2.994 bar** của ba cổ phiếu. VNINDEX có ba hàng không thỏa
quan hệ OHLC nên bị chặn chuẩn hóa, raw vẫn giữ. CLI trả exit 2 khi có
nguồn lỗi chất lượng, kể cả khi replay khớp. Giá điều chỉnh, availability,
lịch sở và quy tắc thực thi chưa được xác nhận; snapshot chưa chuyển sang
engine hoặc tạo lợi suất. Xem [kết quả và giới hạn](docs/research/34-market-price-snapshots.md).

### Đối soát VNINDEX và so chuẩn giá đóng cửa

```powershell
.\run.ps1 index-crosscheck --capture --kbs-run <run-id-KBS>
.\run.ps1 index-crosscheck --replay outputs/index-crosschecks/<run-id>
```

Đọc chart công khai Vietcap và pin nguồn KBS đã lưu, đối chiếu từng trường,
giữ mọi sai lệch/lỗi OHLC. Mốc 2021–2024 có **998/998 close khớp**, còn
open/high/low và volume khác biệt. Tạo comparator close-only, curve gốc
100 và CSV để phát triển Q2; không phát sinh lệnh hoặc sửa bộ OHLCV gốc.
Exit 0 chỉ thể hiện đồng thuận close-only, chưa cấp điều kiện thực thi hay
xác nhận PiT. Không chứng minh các vendor độc lập upstream. Xem
[quy tắc và kết quả](docs/research/35-index-vendor-crosscheck.md).

## 6. Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| Git clone/Drive báo không có quyền | Đăng nhập đúng tài khoản và nhờ chủ dự án cấp quyền cho từng dịch vụ |
| `Missing .venv` | Chạy lại `uv sync` với `UV_PROJECT_ENVIRONMENT=.venv312` theo mục 2 |
| Không tìm thấy pnpm | Cài Node.js và pnpm, mở terminal mới rồi kiểm tra `node --version`, `pnpm --version` |
| `Missing frontend build` hoặc trang chủ trả 503 | Chạy `frontend-install`, sau đó `frontend-build` |
| Kho trống, báo thiếu snapshot/registry | Khôi phục `data/cache/evidence` và snapshot corpus từ Drive đúng cấu trúc mục 3 |
| 24 câu/đối chiếu trả lỗi thiếu `cases.jsonl`, manifest hoặc report | Copy đủ ba thư mục `development-cases`, `development-batches`, `company-reports` từ Drive |
| Checksum không khớp | Kiểm tra tải/giải nén đã hoàn tất; tải lại file nguyên bản, không sửa hash để bỏ qua |
| Ollama chưa kết nối/model chưa cài | Kiểm tra dịch vụ local 11434 và `ollama list`; tải `qwen3:4b` nếu còn thiếu |
| Cổng 8501 đã được sử dụng | Dừng đúng server cũ rồi chạy lại ứng dụng |
| Sửa frontend nhưng giao diện chưa đổi | Build lại, khởi động lại backend nếu đổi API và refresh trình duyệt |

## 7. Phạm vi hiện tại

- Corpus v0.5 có **30.939 tài liệu**: 264 PDF, 675 bài thu thập trực tiếp và
  30.000 bài nhập từ VietOnlineNews. Giữ riêng provenance bản nhập dataset;
  nguồn mirror không được gọi là HTML tải trực tiếp từ báo.
- Bộ phát triển có **24 câu, 72 tham chiếu** cho FPT/HPG/VCB. Batch đã lưu có
  8 câu với nhận định qua kiểm tra trích dẫn, 15 câu từ chối và 1 lượt sinh
  đầu ra chưa hợp lệ. Các trạng thái này không phải tỷ lệ trả lời đúng.
- Đã có bản đối chiếu PDF đủ 24 câu do trợ lý soạn. Ngữ cảnh ghim đủ thông tin
  cho 8 câu, hỗ trợ một phần cho 12 câu và thiếu/sai chủ đề cho 4 câu theo bản
  đối chiếu này; chưa có bộ nhãn người dùng xác nhận độc lập.
- PiT Guard lọc theo timestamp/phiên bản đã cung cấp. Pipeline cuối chỉ dùng báo
  cáo có [bằng chứng ngày công bố](docs/research/62-final-market-and-publication-evidence.md)
  (205/208 báo cáo); phần còn lại bị cách ly. Guard không loại bỏ kiến thức
  tương lai trong trọng số LLM.
- Quote Resolution kiểm nguyên văn/chuỗi số trên văn bản trích xuất, gắn trang,
  offset và hash; chưa bảo đảm đúng ngữ nghĩa, chỉ tiêu, đơn vị hoặc loại bỏ
  mọi ảo giác.
- [Pipeline cuối](docs/research/63-final-pipeline.md) và
  [bộ đánh giá](docs/research/64-final-evaluation.md) đã chạy trên 149 mẫu test
  (13 mã, 12 tháng năm 2025) với cấu hình khóa trước. RQ1 có khác biệt; RQ2 và
  RQ3 chưa kết luận. Nhãn của RQ3 do AI chấm, chưa có nhãn người.
- Danh mục mô phỏng của HAF có phí lỗ 3,3% trong khi VNINDEX tăng 48,4% cùng
  giai đoạn. Đây là mô phỏng trên giá đã lưu, không phải giao dịch thật.
- Các bản cải tiến sau test (tài liệu 66–75) là thăm dò, không thay kết quả khóa.
- Có snapshot giá KBS 2021–2024 cho ba mã phát triển và raw VNINDEX bị
  chặn chất lượng; thực nghiệm cuối dùng bộ giá riêng ở tài liệu 62.
- Có đối soát VNINDEX với Vietcap và comparator giá đóng cửa Q2 phát
  triển. Các sai lệch OHLC/volume còn giữ.

## 8. Tài liệu và cấu trúc mã nguồn

| Đường dẫn | Nội dung |
|---|---|
| `src/pit_haf/data/` | OHLCV, evidence/registry, PiT gateway, nhập dữ liệu và catalog |
| `src/pit_haf/llm/` | Adapter Ollama, schema, giới hạn gọi model và pilot trích xuất |
| `src/pit_haf/verification/` | Đối soát quote và kiểm tra số học |
| `src/pit_haf/research/` | Case pack, batch/evaluator, review và đối chiếu nguồn |
| `src/pit_haf/backtest/` | Hợp đồng, động cơ thực thi và runner giả lập; lịch Q0/Q1, ledger, replay |
| `src/pit_haf/ui/`, `frontend/` | API FastAPI và giao diện React/Vite |
| `configs/`, `data/development/`, `data/corpus/` | Cấu hình, data card, metadata/checksum |
| `tests/` | Kiểm thử offline với fixture tách khỏi dữ liệu thực |
| `docs/research/` | Kiến trúc, protocol, kết quả phát triển và lộ trình |

Đọc [đề cương](docs/de-cuong-nghien-cuu-pit-haf.md),
[hồ sơ nghiên cứu](docs/research/README.md),
[data card v0.5](data/corpus/v0.5/DATA_CARD.md),
[hướng dẫn batch/evaluator](docs/research/16-development-batch-evaluation.md)
và [bản đối chiếu 24 câu](docs/research/development-source-audit-v0.1.md).
Ghi chú đọc paper và bản dịch là tài liệu tham khảo, không phải kết quả thực
nghiệm của đề tài. [Lịch sử khôi phục](docs/RECOVERY-VERIFICATION.md) giữ các
mốc kiểm tra cũ để truy nguyên.
