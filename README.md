# PiT-HAF — Dự án khóa luận được phục hồi

Phục hồi ngày 10/09/2026 từ cuộc trò chuyện do chủ dự án cung cấp:
https://chatgpt.com/s/cx_6aa22a7bbaa481918f53df4155f19eb1

## Mở và chạy trên máy này

Mở thư mục chứa README này trong VS Code. Trong PowerShell tại thư mục này:

```powershell
.\run.ps1 test
.\run.ps1 lint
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

Thứ tự tiếp tục: outcome labeler → signal policy/backtest → ablation và thí
nghiệm khóa → luận văn.

Mỗi bước nên kèm input/output, kiểm thử lỗi và phần tự giải thích khi bảo vệ,
theo mong muốn học từng module trong cuộc trò chuyện gốc.
