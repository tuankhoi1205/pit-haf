# Hồ sơ nghiên cứu PiT-HAF

Cập nhật: 10/11/2026. Đây là đặc tả và kế hoạch phát triển toàn bộ đề tài,
không phải tuyên bố hệ thống đã hoàn thành hoặc đã có kết quả khoa học.

| Hồ sơ | Nội dung |
|---|---|
| [00 — Audit](00-audit.md) | Hiện trạng trước khi sửa, bằng chứng, ưu tiên, phụ thuộc và nghiệm thu |
| [Đề cương Việt Nam](../de-cuong-nghien-cuu-pit-haf.md) | Phạm vi, tên đề tài, RQ và đóng góp dự kiến |
| [01 — Task và dữ liệu](01-task-protocol.md) | Mẫu, nhãn 5 phiên, timeline, provenance, quyết định còn mở |
| [02 — Literature/contribution](02-literature-contributions.md) | Paper gốc, phần kế thừa/tích hợp/đề xuất và claim chưa xác nhận |
| [03 — Kiến trúc](03-architecture.md) | Luồng, contracts, budgets, gateway, memory và threat model |
| [04 — Thực nghiệm](04-experiments-metrics.md) | Baseline, ablation, diagnostics, split, metric và rubric |
| [05 — Roadmap](05-roadmap.md) | Mốc 8–12 tuần, dependencies, pass/fail và tài nguyên |
| [06 — Feasibility/pilot](06-data-local-pilot.md) | Nguồn Việt Nam đã kiểm tra, kế hoạch thu thập và benchmark local |
| [07 — Chạy milestone 1](07-milestone-1.md) | Lệnh tự chạy, kết quả kiểm chứng và câu hỏi bảo vệ |
| [08 — Local pilot](08-local-pilot-results.md) | Ollama đã cài, source snapshots/gateway và các số đo pilot thật |
| [09 — React workspace](09-react-workspace.md) | Dashboard, truy xuất BM25, luồng trích xuất local và kiểm tra trên UI |
| [10 — Corpus v0.2](10-corpus-expansion.md) | Mở rộng 10 mã, coverage theo năm, parser QA và curation có audit |
| [11 — Corpus v0.3](11-corpus-v03.md) | Mở rộng nhiều năm/quý, 13 mã, tải theo batch, retry và bộ lọc kho lớn |
| [12 — Corpus v0.4](12-news-corpus-v04.md) | Bổ sung bài báo, tin chính sách và tin doanh nghiệp; tách HTML/PDF, nguồn đăng và ngày quan sát |
| [13 — Corpus v0.5](13-large-corpus-v05.md) | Thêm 30.000 bài có join URL/ngày gốc; catalog SQLite/FTS5, phân trang server và provenance bản nhập |
| [14 — Single-agent development](14-single-agent-development.md) | Báo cáo nhiều đoạn có kiểm quote/số, 24 case chờ annotation và cấu hình phát triển chưa freeze |
| [15 — Scoped retrieval/review](15-scoped-retrieval-and-review.md) | Lọc đúng mã/kỳ trước truy xuất và màn hình chấm case có revision/hash/export, chưa có human gold |
| [16 — Development batch evaluation](16-development-batch-evaluation.md) | Chạy case trên context cố định, giữ lỗi/ABSTAIN, replay request/response và đối chiếu annotation theo vị trí/chuỗi số |
| [Đối chiếu nguồn 24 câu](development-source-audit-v0.1.md) | Đáp án trợ lý soạn từ PDF đầy đủ, tách đánh giá ngữ cảnh và kết quả gốc; chưa là nhãn độc lập |
| [17 — Tiến độ 23/10/2026](17-progress-20261023.md) | Phần đã triển khai, công việc đang làm và các bước tiếp theo, đối chiếu với artifact hiện có |
| [18 — Truy xuất mục báo cáo tài chính](18-financial-section-retrieval.md) | Profile thử nghiệm, chẩn đoán 24 câu và ba lượt Qwen bị chặn; chưa thay mặc định |
| [19 — Bằng chứng theo ô PDF](19-table-cell-evidence.md) | Locator hàng/cột/năm/đơn vị, selector mã ngắn, sáu lượt Qwen và giới hạn trên bốn mã bổ sung |
| [20 — Đối chiếu bảng trên giao diện](20-table-source-viewer.md) | Parser v0.5 cho tiêu đề/nhãn mới, ảnh PDF có vùng tô, study bảy mã và các kết quả chưa đạt |
| [21 — Chọn và gộp ô theo chỉ tiêu](21-cell-relevance-and-grouping.md) | Lọc cụm chỉ tiêu, gộp bảo thủ có giữ nguồn, chặn số mâu thuẫn và mười lượt phát triển v0.6 |
| [22 — Duyệt từng vị trí ô bảng](22-table-location-reviews.md) | Xác nhận năm phần bằng chứng, lịch sử revision, phát hiện lưu cũ và export; chưa có nhãn thật |
| [23 — Lớp chữ PDF thay thế](23-alternate-pdf-text.md) | Truy xuất từ lớp chữ đọc lại, ACB có ứng viên mới nhưng VCB hồi quy/FPT vượt ngân sách; chưa đổi mặc định |
| [24 — Chọn trang theo cột năm](24-annual-table-page-gate.md) | Nhận diện cột ngày lặp, chặn trang thiếu/sai năm, phục hồi ứng viên VCB và hiển thị đơn vị từng dòng |
| [25 — Chọn tài liệu trước khi đọc bảng](25-table-document-scope.md) | Xem metadata/ngân sách, ghim một version trong phạm vi doanh nghiệp/kỳ/PiT, hai lượt FPT và lý do dừng có link PDF |
| [26 — Đơn vị tiền tệ theo cột năm](26-table-currency-units.md) | Parser v0.9 giữ locator VND của từng cột, chặn đơn vị thiếu/mâu thuẫn và so sánh trên cohort phát triển |
| [27 — Tiến độ 29/10/2026](27-progress-20261029.md) | Phần sử dụng được, bằng chứng còn thiếu và thứ tự từ cohort/OCR đến backtest, Full PiT-HAF và khóa luận |
| [28 — OCR local có locator](28-local-ocr-preview.md) | Tùy chọn Tesseract vie/eng, worker có giới hạn, xem từng từ trên PDF, lưu lỗi và replay OCR bốn trang MWG |
| [29 — OCR vùng và đối chiếu chuỗi số](29-ocr-region-numeric-diagnostic.md) | Chọn vùng một trang, khôi phục tọa độ toàn trang, so sánh 24 chuỗi do trợ lý chép; chưa là nhãn độc lập |
| [30 — Ô OCR và ngữ cảnh nguồn](30-ocr-cell-context.md) | Liên kết số/nhãn/đơn vị, chặn năm điều hướng và số bị tách, hiển thị trường thiếu và hộp từ để đối chiếu |
| [31 — Tiêu đề OCR và nhãn nhiều dòng](31-ocr-header-spatial-links.md) | Ghép nguồn tiêu đề cùng trang, giữ số từ thân bảng, đọc kỳ tài chính/phạm vi và kiểm nhãn xuống dòng; chưa xác nhận facts |
| [32 — Phiếu đối chiếu OCR](32-ocr-source-review.md) | Bản chép có lý do sửa, năm tự nhập theo nguồn, điều kiện xác nhận, revision/conflict và export; chưa là nhãn độc lập |
| [33 — Động cơ thực thi giả lập](33-synthetic-execution-engine.md) | Lệnh trễ phiên, phí/slippage, settlement, sổ tiền/vị thế, lịch Q0/Q1 và replay; chưa có backtest thị trường |
| [34 — Snapshot giá 2021–2024](34-market-price-snapshots.md) | Raw KBS và Decimal, 2.994 bar cổ phiếu, chặn VNINDEX lỗi OHLC, replay và báo điều kiện còn thiếu; chưa chạy lợi suất |
| [35 — Đối soát VNINDEX](35-index-vendor-crosscheck.md) | KBS/Vietcap theo trường, 998 close khớp, giữ lỗi OHLC/volume và tạo comparator close-only; chưa xác nhận dữ liệu thực thi/PiT |
| [36 — Thanh toán theo thời điểm](36-timestamp-settlement.md) | Hai lịch tường minh, giờ về tiền/cổ phiếu, ranh giới open/close/decision và replay; chưa xác minh lịch HOSE/VSDC |
| [37 — Đối soát lịch thanh toán](37-settlement-calendar-audit.md) | Chín thông báo VSD/VSDC, revision, 998 ngày khớp ba mã và T+2 qua đầu năm; lịch HOSE/giờ tài khoản chưa xác minh |
| [38 — Sổ quyền nhận cổ tức/cổ phiếu](38-corporate-action-ledger.md) | Entitlement ledger giả lập, ba sự kiện có nguồn, giữ bất đồng HPG và đối chiếu một thông báo HOSE; chưa tích hợp thực thi giá thật |
| [39 — Thực thi giả lập có cổ tức/cổ phiếu thưởng](39-corporate-execution.md) | Quyền theo lượng nắm giữ trước mở cửa, tài sản chờ về trong NAV/exposure, receipt vào tiền/vị thế một lần và replay; chưa chạy giá thật |
| [40 — Danh mục sự kiện 2021–2024](40-event-catalog.md) | 29 bản ghi DIV/ISS có raw/hash, tách ESOP/phát hành riêng, đối soát bốn thành phần của ba sự kiện nguồn và bổ sung PDF gốc HPG; chưa xác nhận ex-date/lịch sử đầy đủ |
| [41 — Đối chiếu cơ sở giá](41-price-basis-witnesses.md) | Hai mốc giá tham chiếu SSI, locator PDF/ghép sự kiện và chênh lệch với KBS; giữ unknown, không tự suy factor hoặc sửa chuỗi giá |
| [42 — Giá gốc SSI/VNDIRECT](42-dual-trade-price-audit.md) | Sáu chuỗi 998 phiên, phân trang/raw-adjusted và replay; giữ 82 giá trị bất đồng, chưa chọn vendor hoặc đưa vào thực thi |
| [43 — Hồ sơ bất đồng giá](43-price-conflict-dossiers.md) | 82 case/146 ngữ cảnh, 47 dòng CafeF và kiểm số học tham chiếu; ba đồng thuận VNDIRECT, giữ unresolved và không sửa giá |
| [44 — Bộ giá ứng viên và cách ly](44-observed-price-panel.md) | Cố định VNDIRECT, giữ 2.994 bar/82 case, cách ly ba bar; kiểm cửa sổ quan sát và chặn thực thi khi thiếu điều kiện |
| [45 — Thành phần phí/thuế](45-execution-cost-components.md) | Nguồn/phạm vi, tách phí môi giới và thuế bán, chặn nghĩa vụ cổ tức chưa xử lý; 11 probe, chưa phải all-in cost hoặc thực thi |
| [46 — Luồng bằng chứng theo vai trò](46-bounded-evidence-workflow.md) | Hai worker đọc báo cáo/tin, ngân sách và trace; hai smoke/replay thật, giữ các claim bị chặn, chưa phải Full PiT-HAF |
| [47 — Truy xuất theo chỉ tiêu/chủ thể](47-scoped-workflow-retrieval.md) | PDF theo chỉ tiêu/năm, primary ticker và kiểm tên dễ nhầm trước worker; lưu nguyên v0.1 để replay |
| [48 — Trích dẫn đủ năm/đơn vị](48-qualified-financial-quotes.md) | Một claim tài chính với quote liền mạch, kiểm năm/thang VND/phạm vi và giữ nguyên verifier số; chưa đánh giá liên kết cột–giá trị |
| [49 — Worker chọn ô PDF](49-structured-financial-worker.md) | Nhánh CLI từ context đã ghim, chọn mã ô với năm locator, chặn fact chưa duyệt và replay từ raw PDF/model |
| [50 — Phân tích ô PDF trên web](50-structured-analysis-ui.md) | Chạy nguồn và worker, lịch sử/lỗi, tô năm vùng trên PDF; giữ chốt fact chưa duyệt, kiểm desktop/mobile |
| [51 — Độ phủ chuẩn bị ô PDF](51-structured-preparation-coverage.md) | Kiểm 24 câu ở hai dạng đầu vào/hai mode, ghim catalog, tính lại xếp hạng và bảng; không gọi model hoặc tính accuracy |
| [52 — Chọn PDF đọc được](52-readable-document-selection.md) | Lấy mẫu lớp chữ trước khi chọn nguồn, phục hồi đoạn HPG nhưng giữ chốt phạm vi còn thiếu; so sánh cùng 96 đầu vào |
| [53 — Trang bảng có phạm vi](53-qualified-table-pages.md) | Tiêu đề cùng trang, parser header/cột đơn vị v0.10; thêm ứng viên HPG và giữ hồi quy VCB-assets, chưa gọi model |
| [54 — Tiêu đề theo vùng bảng](54-panel-caption-pages.md) | Kiểm vị trí tiêu đề, đơn vị theo cột năm v0.11; engine đăng ký cố định, cache có giới hạn và giữ cả QA không đạt |
| [55 — Chọn ô đã chuẩn bị](55-prepared-cell-selection.md) | Qwen chọn một ID từ context đã replay, ngân sách chung 24 lượt, dừng runtime/digest và giữ kết quả chưa duyệt |
| [56 — Thứ tự và mã ô](56-cell-order-diagnostic.md) | Control, đảo giữ ID và đảo gán lại ID; so canonical cell, không lấy chọn cùng C1 làm bằng chứng đúng |
| [57 — Chốt kiểm tra lựa chọn ô](57-guarded-cell-review.md) | Kiểm thứ tự, loại báo cáo cùng vùng bảng và nhãn chỉ tiêu; màn hình giải thích từng câu, không tạo gold |
| [58 — Định vị BCTC và giải chỉ tiêu VAS](58-concept-statement-resolution.md) | Parser v0.12, trang có tiêu đề riêng, mã số/nhãn chỉ tiêu chung và đẳng thức kế toán; bất biến thứ tự, không gọi model |
| [59 — Probe nhất quán kế toán](59-statement-identity-probe.md) | Quy tắc v0.1 đã khóa trên 75 PDF chưa dùng để viết quy tắc; độ phủ, đẳng thức kế toán và phân tích lỗi |
| [60 — Bộ giải BCTC v0.2](60-statement-resolver-v02.md) | Parser v0.13, công thức in mở rộng mẫu; nhóm phát triển 8→23/43, nhóm mã giữ lại 6→9/32, 0 đẳng thức sai |
| [61 — Protocol thực nghiệm cuối v1.0](61-final-experiment-protocol.md) | Mẫu hằng tháng, test 2025, 13 mã, ngày công bố có bằng chứng; ma trận cuối, endpoint và khóa test |
| [62 — Dữ liệu thực nghiệm cuối](62-final-market-and-publication-evidence.md) | Giá VNDIRECT 768 phiên, GDKHQ hợp ba nhân chứng, 379/390 nhãn; 152/181 báo cáo có bằng chứng ngày công bố (v1.1: 179/208 với corpus bổ sung ACB/BIDV; v1.2: 205/208), cảnh báo file đã thay |
| [63 — Pipeline thực nghiệm cuối v1.0](63-final-pipeline.md) | Cổng thời gian, BM25 qua cổng, công cụ dòng BCTC 21/75, prompt v1.1, các nhánh L0–HAF/A5/A7/D2, replay |
| [64 — Bộ đánh giá thực nghiệm cuối](64-final-evaluation.md) | Endpoint chính v1.0; chỉ số phụ v1.1 đăng ký trước: danh mục có phí, Q0/Q2, Brier/ECE, độ trễ, ngưỡng abstention trên validation, horizon 1/20; mẫu nhãn người RQ3 rút trước |
| [65 — Biến thể có suy luận](65-thinking-variant.md) | Thí nghiệm đăng ký thứ hai: cùng pipeline và prompt v1.4 với suy luận của model được bật. Đã dừng ở lượt thử runtime ngày 13/12/2026: 3/10 lượt gọi đúng lược đồ, mỗi lượt khoảng 8,5 phút |
| [66 — Biến thể model Instruct](66-instruct-variant.md) | Thí nghiệm đăng ký bổ sung: cùng pipeline, prompt và thiết lập v1.4 với model Qwen3-4B-Instruct-2507 được huấn luyện để trả lời thẳng; khóa test riêng ghim phiên bản Ollama; so sánh theo cặp với bản chính |
| [67 — Tài liệu tham khảo bổ sung](67-literature-update-202612.md) | 21 bài báo chưa có trong hồ sơ dự án, đã kiểm tên và tác giả trên arXiv ngày 21/12/2026, xếp theo sáu nhóm và ghi chỗ dùng trong khóa luận. Mới đọc phần tóm tắt, chưa đọc toàn văn. |
| [68 — Phân tích hậu kiểm](68-posthoc-analysis.md) | Thăm dò, chọn sau khi đã xem kết quả test, không phải chỉ tiêu đã đăng ký: tỉ lệ dự đoán UP so với tỉ lệ nhãn UP theo nhánh, theo mã, theo tháng; bảng nhầm lẫn; độ tự tin so với đúng sai; đồng thuận giữa các nhánh; số lần từ chối trả lời |
| [69 — Đề xuất cải tiến](69-improvement-proposals.md) | Bảy đề xuất chưa chạy để người làm khóa luận chọn (hiệu chỉnh độ lệch UP, lời nhắc xét hai phía, bước phản biện, tín hiệu giá, độ tự tin từ sự nhất quán, mô hình lớn hơn, chi phí giao dịch). Viết sau khi đã đọc test nên không thể thay kết quả đã khóa. |
| [70 — Cải tiến v2: lời nhắc xét hai phía](70-prompt-variant-v2.md) | Thí nghiệm thăm dò sau khi đã đọc test (đề xuất P2): chỉ đổi hai lời nhắc của nhánh L2 trên model và runtime của bản Instruct, so theo cặp với bản Instruct để tách tác dụng của lời nhắc; quy tắc ghi trước khi xem validation; kết quả test: không tốt hơn bản Instruct, không dùng |
| [71 — Cho model kiểm nghĩa của nhận định](71-claim-support-check.md) | Thí nghiệm thăm dò sau khi đã đọc test (đề xuất P3, phạm vi hẹp): model Qwen3-4B-Instruct đọc từng nhận định của bảng RQ3 cùng bằng chứng nó trích, so với nhãn AI và với bước kiểm số có sẵn; lời nhắc chọn trên bộ đối chứng không dùng nhãn, quy tắc ghi trước khi chạy; kết quả: tìm được 20/28 nhận định không có căn cứ so với 9/28 của bước kiểm số; đọc cùng tài liệu 72 vì tác dụng yếu hơn khi kiểm lại |
| [72 — Kiểm lại P3 trên nhận định mới](72-claim-support-replication.md) | Thí nghiệm thăm dò: giữ nguyên lời nhắc và model của tài liệu 71, đo một lần trên các nhận định có câu chữ và đoạn trích chưa từng có trong bảng RQ3; nhãn AI do hai agent chấm độc lập, agent thứ ba chấm mục khác nhau; quy tắc ghi trước khi rút bảng; kết quả: vẫn hơn bước kiểm số nhưng chỉ tìm được 24/54 nhận định không có căn cứ, chưa đủ làm bộ lọc |
| [73 — Sửa dòng tóm tắt giá và bước kiểm số](73-price-line-and-number-check.md) | Thí nghiệm thăm dò trên validation: đưa đủ chỉ số của VNINDEX vào dòng giá HAF đọc, và cho bước kiểm số đọc cả phần đầu dòng bằng chứng; so với bản Instruct cùng model và runtime, nhãn AI chấm mù; nhận định về giá không có căn cứ giảm từ 40,7% xuống 11,0%, nhưng dự báo không tốt lên |
| [74 — Dọn và sửa trích dẫn](74-citation-repair.md) | Thí nghiệm thăm dò không gọi model: đọc lại ID viết sai dạng (trích dẫn hợp lệ của bản Instruct từ 89–94% lên 100%), thêm dòng bằng chứng còn thiếu (một nửa số nhận định được sửa vẫn sai) và sửa dấu phân cách hàng nghìn (không có căn cứ từ 95% xuống 29% ở nhóm được sửa); nhãn AI chấm mù trước/sau; không đổi dự báo |
| [75 — Số BCTC theo tỷ đồng](75-statement-units.md) | Thí nghiệm thăm dò chỉ trên validation: đưa số báo cáo tài chính vào HAF theo tỷ đồng thay vì từng đồng, để model không phải tự đổi đơn vị; quy tắc đặt trước khi chạy; nhãn AI chấm mù hai phía. Kết quả: chưa kết luận (57/109 so với 57/103 nhận định không có căn cứ), không đưa vào HAF; chỉ chạy lại cũng làm 8 trong 29 mẫu của bản chính đổi hướng |
| [76 — Danh mục với lô, biên độ và trượt giá](76-portfolio-frictions.md) | Thí nghiệm thăm dò không gọi model (đề xuất P7): chạy lại danh mục 1/N đã đăng ký với lô 100 cổ phiếu, biên độ ±7%, trượt giá theo bước giá và trần khối lượng, ở bốn mức vốn; tái lập đúng số đã niêm phong khi tắt mọi quy tắc. Ở vốn 1 tỷ và một bước giá trượt, HAF trên test lỗ 6,2% thay vì 3,3%; không nhận định nào đổi |
| [77 — Thứ tự viết các trường của bản Instruct](77-field-order.md) | Thí nghiệm thăm dò chỉ trên validation: mọi câu trả lời của bản Instruct được viết theo thứ tự bảng chữ cái của tên trường (kết luận trước lập luận), khác thiết kế của bộ lời nhắc; bản sửa đổi tên khóa để khôi phục thứ tự và so với các lượt Instruct đã lưu; quy tắc commit trước khi gọi model. Kết quả: thứ tự viết làm đổi quyết định (HAF trả lời 66/76 → 39/76 mẫu, phần lớn chuyển sang ABSTAIN) nhưng dự báo không tốt hơn; không đưa vào HAF, không chạy test |
| [78 — Chạy lại thì câu trả lời đổi bao nhiêu](78-rerun-noise.md) | Phép đo trên development và validation, không sửa gì và không đọc nhãn: cùng yêu cầu, cùng model, cùng bản Ollama được chạy lại để đếm số câu trả lời và số hướng dự đoán thay đổi; giả thuyết là câu trả lời phụ thuộc vào bộ nhớ đệm lời nhắc của máy chủ; quy tắc đặt trước khi chạy. Kết quả 26/12/2026: chạy lại cùng lịch sử thì lặp lại được ở cả hai model (87/87 và 127/127 câu trả lời); khác lịch sử thì 1/136 và 1/126 câu trả lời đổi, và 1/24 hướng HAF của bản chính đổi; 8/29 hướng đổi ở tài liệu 75 vì thế đi cùng việc đổi bản Ollama, không phải mức dao động của một lần chạy lại |
| [79 — Chẩn đoán runtime của bản chính](79-runtime-diagnostic.md) | Chẩn đoán đã đăng ký ở tài liệu 66, chỉ trên validation: cấu hình chính được chạy lại trên Ollama 0.40.24 đóng băng để so với run đã khóa trên 0.40.21, và để so bản Instruct với bản chính khi cùng môi trường chạy; quy tắc đặt trước khi chạy |

Tài liệu trong thư mục này là protocol đang phát triển. Ghi chú đọc paper
03/09/2026 và bản dịch trong `docs/translations/` là tài liệu tham khảo; dữ liệu,
quy tắc Mỹ và số liệu paper không trở thành protocol/kết quả Việt Nam của đề tài.

Trường, giảng viên, mẫu luận văn, deadline cụ thể, số giờ làm mỗi tuần và ngân sách
tài nguyên bổ sung: **chưa xác định**. Kết quả thực nghiệm cuối nằm ở
tài liệu 64 và 66. Các ngưỡng pilot trong tài liệu 01–60 là đề xuất để phát triển,
không phải đăng ký thực nghiệm cuối. Protocol cuối là tài liệu 61; test đã mở, nên
thử nghiệm sau đó chỉ là thăm dò và không thay kết quả đã khóa.
