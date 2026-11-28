# Chương 3. Dữ liệu và hiện thực hệ thống

> Bản thảo nội dung ngày 15/11/2026, có hỗ trợ biên soạn của trợ lý.
> Nội dung phản ánh các thành phần hiện có và các giới hạn đã ghi nhận.
> Đây chưa phải chương đã định dạng theo mẫu trường, kết quả đánh giá
> độc lập hoặc bản thuyết minh đã được giảng viên duyệt.

## 3.1. Phạm vi hiện thực

Hiện thực được tổ chức thành các module Python cho dữ liệu, truy xuất,
agent, kiểm chứng và thực nghiệm; FastAPI cung cấp dịch vụ cho giao diện
React/Vite. Ollama phục vụ mô hình Qwen3:4b ở local. Vai trò của mô hình
là xử lý yêu cầu trên ngữ cảnh được cấp, gồm trích xuất có cấu trúc và
chọn ứng viên bằng chứng. Dự án sử dụng mô hình có sẵn; corpus không
được dùng để huấn luyện một LLM mới.

Luồng phần mềm đang có hỗ trợ thu thập và khảo sát nguồn, truy xuất tài
liệu, báo cáo doanh nghiệp, lựa chọn ô PDF và các phép kiểm chứng lưu
được dấu vết. Các nhánh fundamental/news hiện chạy tuần tự với ngân
sách giới hạn. Không đồng nhất các nhánh này với toàn bộ kiến trúc
phân cấp trong Chương 2: điều phối technical/peer, graph, memory và
risk theo thiết kế đầy đủ vẫn chưa được xác nhận hoàn chỉnh.

Phần trình bày dưới đây tập trung vào đường đi từ tài liệu đến ứng viên
bằng chứng. Các bộ phận liên quan đến thực thi giao dịch được mô tả
theo trạng thái hiện có, không đưa kết quả giả lập vào kết luận hiệu
quả đầu tư trên thị trường thật.

## 3.2. Kho dữ liệu và bộ câu hỏi phát triển

### 3.2.1. Corpus phục vụ truy xuất

Theo metadata corpus v0.5, kho có 30.939 tài liệu, gồm 264 PDF, 675 bài
thu thập trực tiếp và 30.000 bài nhập từ dataset. Đây là số bản ghi
trong kho, không phải số báo cáo tài chính độc lập đã được chuẩn hóa
thành bảng. Tin bài có thể cung cấp bối cảnh thị trường và doanh nghiệp;
chúng không thay thế BCTC khi câu hỏi yêu cầu một chỉ tiêu kế toán có
năm, đơn vị và phạm vi hợp nhất cụ thể.

PDF được giữ cùng thông tin nguồn và văn bản trích xuất. Văn bản dùng
cho tìm kiếm, ghim trích dẫn và khảo sát; parser theo hình học bổ sung
liên kết giữa nhãn, cột năm, giá trị và vùng bảng. Không suy rằng đã có
bộ BCTC dạng bảng được xác nhận độc lập cho toàn bộ doanh nghiệp chỉ
vì PDF đã được trích xuất text.

Corpus có thể chứa bản ghi trùng chủ đề, nhiều phiên bản hoặc bài viết
nhắc đến nhiều doanh nghiệp. Vì vậy, số lượng tài liệu không tự chứng
minh độ phủ của câu hỏi, tính sẵn sàng theo thời gian hoặc độ đúng của
trích xuất. Cần báo riêng số nguồn vượt từng điều kiện của gateway và
số câu thực sự nhận được context có thể sử dụng.

### 3.2.2. Bộ case phát triển

Bộ phát triển gồm 24 câu hỏi của FPT, HPG và VCB, mỗi doanh nghiệp tám
câu, cùng 72 tham chiếu bằng chứng được ghim theo phiên bản, trang và
đoạn nguồn. Phiên bản v0.2 giữ ID và câu hỏi của v0.1 nhưng tạo pack
nguồn mới theo doanh nghiệp, loại tài liệu và kỳ báo cáo. Việc giữ pack
cũ cho phép phân biệt thay đổi bộ lọc với thay đổi nội dung câu hỏi.

Bộ này dùng để phát hiện lỗi và phát triển phương pháp; chưa là tập
test giữ kín. Một số thí nghiệm chuẩn bị ô sử dụng biến thể câu hỏi có
bổ sung năm 2024. Phải ghi rõ biến thể đó, không báo kết quả như thể
đầu vào chưa thay đổi. Các câu về so sánh, kế hoạch, rủi ro hoặc nhiều
khía cạnh cũng không thể luôn quy về chọn đúng một ô số.

Đáp án và đối chiếu do trợ lý biên soạn được giữ nguồn gốc hỗ trợ. Số
nhãn người dùng xác nhận độc lập hiện là 0. Không dùng những đối chiếu
này làm human gold, không đưa chúng vào prompt để rồi báo tỷ lệ trả lời
đúng trên cùng bộ câu hỏi. Việc bổ sung nhãn độc lập cần có thao tác
đọc nguồn và quyết định của người chấm được lưu riêng.

### 3.2.3. Giá thị trường và dữ liệu thực thi

Dự án có provider OHLCV, snapshot giá và các nhánh đối soát cơ sở giá,
sự kiện doanh nghiệp, lịch thanh toán và thành phần chi phí. Tồn tại
dữ liệu 2021–2024 chưa đồng nghĩa mọi mẫu đã đủ điều kiện cho backtest.
Cần xác định đúng phiên bản, tính điều chỉnh của giá, lịch phiên, sự
kiện quyền và giả định thực thi trước khi kết hợp chúng.

Các engine giả lập hiện dùng để kiểm logic độ trễ, lô, phí, thanh toán
và tồn kho. Kịch bản tự tạo có giá trị kiểm chứng phần mềm nhưng không
đo chất lượng dự báo tài chính. Bản thảo này không báo lợi nhuận thực
nghiệm thị trường hoặc tuyên bố năm baseline đã hoàn thành.

### 3.2.4. Dữ liệu cho thực nghiệm cuối

Protocol v1.0 cần bốn đầu vào, và cả bốn được thu bằng một GET cho mỗi nguồn, lưu
nguyên byte, niêm phong và dựng lại được (tài liệu nghiên cứu 62):

- **Giá:** bảng giá một vendor (VNDIRECT) cho 13 mã và VNINDEX, 768 phiên từ 01/2023
  đến 01/2026, đủ phiên cho cả 13 mã.
- **Ngày giao dịch không hưởng quyền:** hợp của ba nhân chứng là sự kiện Vietcap, giá
  tham chiếu và hệ số điều chỉnh, tổng cộng 73 ngày.
- **Nhãn 5 phiên:** 379/390 mẫu khung có nhãn; 11 mẫu bị bỏ vì có ngày GDKHQ trong cửa
  sổ.
- **Ngày công bố có bằng chứng:** có cho 152/181 phiên bản báo cáo trong universe;
  phần còn lại bị cách ly.
- **Corpus bổ sung:** 27 phiên bản báo cáo thường niên FY2022–FY2023 của ACB và BIDV, tải
  từ trang doanh nghiệp. Vietcombank không còn đăng hai năm này.
  Bản v1.1 của bằng chứng ngày công bố dùng thêm bản ghi CMS của ACB và danh sách của BIDV;
  có 179/208 phiên bản được chứng minh, và 153/156 mẫu test có báo cáo thường niên qua cổng.
  Bản v1.2 sửa quy tắc đọc ngày phát hành trên danh sách của Techcombank, nâng lên 205/208.

Mốc khả dụng của một báo cáo lấy ngày muộn nhất trong các nhân chứng (luồng công bố
thông tin của công ty chứng khoán, ngày trên trang danh sách của doanh nghiệp), cộng
một ngày. Nếu đường dẫn file cho thấy bản đang giữ được tải lên sau đó, mốc lùi tiếp
tới ngày tải lên. Tài liệu không có nhân chứng vẫn bị cách ly. Nhãn hướng của tập test
không được tóm tắt trước khi các nhánh được khóa.

## 3.3. Phiên bản, thời điểm và quyền dùng bằng chứng

### 3.3.1. Định danh tài liệu

Mỗi bằng chứng cần giữ liên kết với bản ghi logic và phiên bản cụ thể.
Hash SHA-256 ràng buộc nội dung với bytes đã thu thập; locator liên kết
trích dẫn hoặc ô số với phần nguồn tương ứng. Đổi nội dung nhưng giữ
nguyên tên file không được xem là cùng một phiên bản chỉ vì đường dẫn
không đổi.

Hash giúp phát hiện khác biệt so với bản đã ghim. Nó không tự xác nhận
tổ chức phát hành, tính đúng đắn của thông tin hoặc thời điểm công bố
lịch sử. Khi toàn bộ metadata và seal đều thuộc quyền sửa của một chủ
máy, dấu vết nội bộ cũng không thay thế một bên làm chứng độc lập.

### 3.3.2. Chế độ hiện tại và PiT strict

Gateway kiểm tra metadata khả dụng được cấp cho đúng phiên bản tài
liệu. Thời điểm sự kiện hoặc năm ghi trong BCTC không tự thay thế thời
điểm tài liệu đã được công chúng tiếp cận. Ngày ký, tên file, thời điểm
tải về và HTTP Last-Modified cần được phân biệt trong provenance.

Chế độ hiện tại phục vụ khảo sát các nguồn đang có. Chế độ strict yêu
cầu điều kiện thời gian/phiên bản chặt hơn và chặn nguồn thiếu proof.
Với corpus đang khảo sát trước protocol cuối, cohort PiT strict vẫn bằng 0. Registry
ngày công bố v1.0 (mục 3.2.4) là đầu vào để mở cohort này, nhưng gateway chưa được nối
với registry đó. Kết quả rỗng
được giữ trong mẫu số và có lý do, không tự đổi sang chế độ hiện tại
để tạo một câu trả lời trông đầy đủ.

Guard chỉ kiểm đường truyền dữ liệu của hệ thống. Nó không loại bỏ
kiến thức tương lai có thể nằm trong trọng số LLM. Do đó, ngay cả khi
một nguồn vượt gateway, vẫn phải phân biệt chống rò rỉ qua retrieval
với ảnh hưởng của pretraining khi diễn giải thực nghiệm.

## 3.4. Từ PDF đến context có cấu trúc

### 3.4.1. Trích dẫn văn bản

Quote Resolution tìm trích dẫn trong văn bản đã trích xuất, giữ trang,
offset ký tự và hash nguồn. Đối soát chuỗi số giúp chặn phát biểu có
giá trị không xuất hiện trong phần nguồn được trích. Offset này thuộc
văn bản trích xuất, không phải tọa độ ký tự trên hình ảnh PDF.

Khớp quote không bảo đảm một số có đúng ý nghĩa câu hỏi. Ví dụ, một
đoạn có cả thực hiện năm nay, năm trước và kế hoạch năm sau vẫn có
thể chứa nguyên chuỗi số model nêu. Đánh giá phải xét năm, đơn vị,
phạm vi doanh nghiệp và bản chất chỉ tiêu ngoài việc chuỗi có tồn tại.

### 3.4.2. Ô số theo hình học

Parser v0.11 tái dựng các từ và bounding box trên trang, nhận diện
header năm và liên kết nhãn/giá trị với từng cột. Trang có hai bảng
đặt cạnh nhau được chia theo panel; tiêu đề và phạm vi của bảng bên
trái không được tự áp cho bảng bên phải. Đơn vị có thể nằm theo cột
năm nên cũng cần gắn với header phù hợp thay vì áp một dòng chữ cho
toàn trang.

Context chỉ giữ những ô vượt các điều kiện của nhánh chuẩn bị. Mỗi
ứng viên còn các trường năm, đơn vị, phạm vi, trang, source hash,
cell ID và version ID cùng tham chiếu từ gốc. Việc chuẩn bị đủ các
trường này tạo một đối tượng có thể kiểm lại, chưa biến nó thành số
liệu đã được người đọc xác nhận đúng ngữ nghĩa.

Trên biến thể câu hỏi bổ sung năm của batch v0.11, 10/24 câu hiện tại
có context và 14 câu chưa có. Đây là độ phủ chuẩn bị theo cấu hình
development, không phải tỷ lệ trả lời đúng. Trong mode strict, thiếu
nguồn đủ điều kiện nên không chuẩn bị được context cho 24 câu.

### 3.4.3. Worker chọn mã ô

Worker cho Qwen chọn mã từ danh sách context theo JSON Schema. Giá
trị số và locator được lấy lại từ ứng viên gốc; không chấp nhận model
tự viết lại số, thay đơn vị hoặc tự bổ sung một tài liệu ngoài context.
Mỗi câu có ngân sách lượt sinh giới hạn. Câu thiếu context không gọi
model; timeout, JSON không hợp lệ hoặc model digest bất thường được
lưu thành trạng thái riêng.

Mã hiển thị C1–Cn chỉ có ý nghĩa trong một request. Khi đổi thứ tự
hoặc gán lại mã, cùng chuỗi C1 có thể trỏ đến ô khác. Vì thế, đối
chiếu lựa chọn dùng cặp `(version_id, cell_id)`, không dùng mã hiển
thị như một định danh bằng chứng toàn cục.

## 3.5. Kiểm tra độ tin cậy sau lựa chọn

Sơ đồ sau mô tả nhánh chọn ô và kiểm tra đã hiện thực. Các lần chọn
của model được lưu trước; bước chốt kiểm tra sử dụng chúng bằng replay.

```mermaid
flowchart TD
  A[PDF và phiên bản đã ghim] --> B[Gateway theo chế độ thời gian]
  B --> C[Panel, header năm, đơn vị và ô ứng viên]
  C -->|Có context| D[Qwen chọn ID; lưu request và response]
  C -->|Thiếu context| E[Chưa có ô đủ điều kiện]
  D --> F[Control và hai phép đảo; lưu từng trial]
  F --> G[Replay nguồn và kiểm thứ tự, loại báo cáo, nhãn]
  G -->|Qua các chốt| H[Ứng viên chờ đối chiếu độc lập]
  G -->|Có lý do chặn| I[Giữ ô bị chặn cùng lý do]
  H --> J[Hiển thị bản lưu; verified facts rỗng, ABSTAIN]
  I --> J
  E --> J
```

### 3.5.1. Kiểm tra thứ tự ứng viên

Thí nghiệm thứ tự giữ nguyên câu hỏi, nguồn, số, năm, đơn vị, phạm vi
và locator, chỉ đổi cách trình bày danh sách. Ba nhánh gồm control,
đảo giữ mã gốc và đảo gán lại mã theo vị trí. Control là lượt inference
mới, được so với lựa chọn đã lưu trước đó; hai phép đảo được so với
control trong cùng run.

Context một ô không có biến thiên thứ tự hữu ích; runner giữ trạng
thái skip cho hai phép đảo. Context rỗng không sinh lựa chọn. Những
trường hợp này cần được báo riêng để tránh tăng giả tạo số ca ổn
định. Các quan sát của thí nghiệm chỉ mô tả độ ổn định trên bộ phát
triển, chưa xác định cơ chế nội tại của model hoặc độ đúng câu trả lời.

### 3.5.2. Chốt loại báo cáo và nhãn chỉ tiêu

Module `cell_reliability` tiếp nhận các lựa chọn đã replay. Trước hết,
nó yêu cầu đủ ba arm có lựa chọn hợp lệ, cùng canonical cell và model
digest ổn định; control cần khớp lần chọn trước. Không đủ phép thử
hoặc đổi ô theo thứ tự là lý do chặn tự động.

Tiếp theo, module tái dựng bảng từ word boxes, ràng buộc ô với header
và panel riêng, rồi phân loại tiêu đề vùng bảng. Chẳng hạn, câu hỏi
về tài sản cần bằng chứng thuộc cân đối/tình hình tài chính; một dòng
biến động khoản phải trả trong lưu chuyển tiền tệ không đủ chỉ vì nhãn
có từ liên quan đến nợ. Tên báo cáo được hỏi trực tiếp được ưu tiên
hơn những từ chỉ tiêu chung xuất hiện trong câu.

Các quy tắc bổ sung kiểm tra liên quan của nhãn, tổng tài sản so với
thành phần, dòng tiền hoạt động so với dòng tiền cả năm, chỉ tiêu
trung gian, nhãn bị cắt và câu hỏi nhiều khía cạnh. Đây là heuristic
bảo thủ dùng cụm từ chung, chưa thay một người đọc BCTC và chưa bao
phủ mọi cách diễn đạt tài chính.

| Đầu ra | Cách sử dụng |
|---|---|
| Qua kiểm tra, chờ đối chiếu | Giữ ứng viên để đọc nguồn độc lập |
| Bị chặn | Giữ ô đã chọn và các lý do chặn trong lịch sử |
| Chưa có ô đủ điều kiện | Báo thiếu context, không tạo một lựa chọn giả |

Mọi nhánh đều giữ danh sách verified facts rỗng và dự báo ABSTAIN.
Một ca qua kiểm tra không được tính là nhãn đúng; chặn một ca một
ô cũng không chứng minh con số của ô đó sai. Chốt kiểm tra kiểm soát
việc sử dụng ứng viên, chưa giải quyết nguyên nhân model nhạy thứ tự.

## 3.6. Archive, replay và giao diện

### 3.6.1. Bản lưu có thể kiểm lại

Mỗi run lưu cấu hình, hash code, liên kết archive nguồn, kết quả và
seal liệt kê hash các file. Các run có model còn giữ request, schema,
response, digest và trạng thái lỗi. Không thực thi code đọc từ archive;
replay dùng code hiện hành đã đối chiếu hash để tính lại kết quả từ
nguồn và response được ghi.

Build của nhánh chốt kiểm tra mới dùng các thí nghiệm đã lưu, không
gọi model. Replay đầy đủ đi qua chuỗi nguồn PDF, context và phép xử
lý để so kết quả từng file. Nó không chứng minh một inference mới
sẽ sinh đúng cùng response, vì ngay cả cấu hình seed/temperature cố
định cũng không tự bảo đảm điều đó trên mọi runtime.

Git giữ mã nguồn, cấu hình, tài liệu và metadata nhỏ. PDF, corpus,
model output, run và log được giữ local để tránh đưa khối dữ liệu lớn
hoặc nội dung nguồn vào repository. Metadata chỉ ra archive cần có;
người chạy trên máy khác phải khôi phục dữ liệu tương ứng thay vì
chỉ clone code rồi mặc định mọi báo cáo đã có sẵn.

### 3.6.2. Hiển thị từng câu và giới hạn quyền ghi

Trong tab Phân tích tài liệu, màn hình kiểm tra độ tin cậy cho phép
xem câu hỏi, lọc doanh nghiệp, chuyển hiện tại/PiT strict và đọc lý
do giữ hoặc chặn ứng viên. Ô đã chọn được trình bày cùng nhãn, số,
đơn vị, năm, phạm vi, trang và tiêu đề vùng bảng. Liên kết PDF mở
nguồn local để người đọc tiếp tục đối chiếu.

API của màn hình chỉ đọc báo cáo đã đăng ký bằng seal trong metadata
phát hành. Khi xem, backend kiểm bản lưu và binding code/policy;
không replay lại raw PDF hoặc gọi model. Cờ phản hồi phân biệt thao
tác xem này với kiểm chứng nguồn đầy đủ bằng CLI. Thiếu archive hoặc
hash không khớp được báo rõ, không tự tạo một kết quả thay thế.

Màn hình chưa có thao tác biến ứng viên thành gold và không tạo review
DB thật. Thiết kế này giữ tách biệt kết quả kiểm tra tự động với xác
nhận của con người. Những luồng nhập review độc lập hiện có ở khu vực
khác vẫn cần người chấm tự đọc và chịu trách nhiệm về nội dung xác nhận.

## 3.7. Phạm vi kiểm chứng của hiện thực

Kiểm thử phần mềm kiểm tra hợp đồng, lỗi, trạng thái từ chối, ánh xạ
ô, giả mạo archive và khả năng tính lại. Lint, frontend build và QA
trình duyệt kiểm cấu trúc code và khả năng sử dụng màn hình. Các phép
kiểm này cần cho độ tin cậy vận hành nhưng không thay semantic accuracy,
độ đúng nhãn dự báo hoặc hiệu quả danh mục.

Khi báo cáo thực nghiệm cần tách ít nhất ba tầng: số nguồn đủ điều
kiện, số context/lựa chọn vượt kiểm tra tự động và số kết quả được
đối chiếu độc lập. Một câu thiếu context, một lượt JSON lỗi và một
ứng viên bị chặn là ba tình huống khác nhau; giữ riêng chúng giúp
xác định lỗi thuộc dữ liệu, truy xuất, model hay bộ kiểm chứng.

Bằng chứng hiện thực của chương được đối chiếu tại
[corpus v0.5](../../data/corpus/v0.5/DATA_CARD.md),
[bộ case v0.2](../../data/development/v0.2/DATA_CARD.md),
[gateway](../../src/pit_haf/data/gateway.py),
[Quote Resolution](../../src/pit_haf/verification/quotes.py),
[parser v0.11](../../src/pit_haf/data/pdf_tables_v11.py),
[worker chọn ô](../../src/pit_haf/research/prepared_cell_selection.py),
[chẩn đoán thứ tự](../research/56-cell-order-diagnostic.md),
[chốt kiểm tra và API](../research/57-guarded-cell-review.md) và
[engine giả lập](../research/33-synthetic-execution-engine.md).

Chương thực nghiệm cần sử dụng các run được ghim cùng dữ liệu và
đánh giá độc lập. Chương này ghi nhận cách hiện thực và ranh giới
kiểm chứng, không đưa ra một kết luận sớm về ưu thế của toàn bộ PiT-HAF.
