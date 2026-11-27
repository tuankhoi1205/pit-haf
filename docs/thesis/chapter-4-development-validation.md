# Chương 4. Kiểm chứng phát triển và giới hạn thực nghiệm

> Bản thảo nội dung ngày 15/11/2026, có hỗ trợ biên soạn của trợ lý.
> Chương này tổng hợp các artifact phát triển được ghim trong repository.
> Các đếm về context, lựa chọn và kiểm tra tự động không phải độ chính
> xác ngữ nghĩa. Chưa có kết quả thực nghiệm cuối hoặc backtest thị
> trường để kết luận hiệu quả của toàn bộ PiT-HAF.

## 4.1. Câu hỏi và phạm vi kiểm chứng

Các lượt phát triển hiện tập trung vào ba câu hỏi vận hành. Thứ nhất,
hệ thống có chuẩn bị được bằng chứng số với năm, đơn vị, phạm vi và
locator từ những PDF đã thu thập hay không? Thứ hai, model có lựa chọn
ổn định khi cùng bộ bằng chứng được trình bày theo thứ tự và mã khác
nhau hay không? Thứ ba, kết quả lưu có thể được tính lại và chặn những
thay đổi không phù hợp với nguồn hoặc protocol hay không?

Ba câu hỏi này không tương đương câu hỏi nghiên cứu cuối về chất lượng
phân tích, dự báo lợi suất hoặc hiệu quả danh mục. Một hệ thống có thể
lưu đầy đủ dấu vết nhưng vẫn chọn sai chỉ tiêu. Ngược lại, thiếu context
hoặc từ chối có thể là hành vi đúng theo quy tắc sử dụng bằng chứng,
không thể tự gán là một câu trả lời sai mà chưa xác định mục tiêu chấm.

Đơn vị khảo sát hiện là 24 development cases cho ba doanh nghiệp
FPT, HPG và VCB. Bộ câu hỏi đã được dùng nhiều lần để phát triển bộ
lọc, parser và kiểm tra; các kết quả trên bộ này không được diễn giải
như kết quả test giữ kín hoặc khả năng tổng quát trên VN30.

## 4.2. Điều kiện dữ liệu và cách ghi mẫu số

### 4.2.1. Bộ câu hỏi, nguồn và mode

Các case giữ liên kết với pack nguồn, phiên bản tài liệu và trang.
Nhánh chuẩn bị bảng khảo sát hai dạng câu hỏi: câu gốc và câu được
bổ sung năm 2024. Khi báo đếm, cần phân biệt dạng câu hỏi vì parser
và selector có thể yêu cầu kỳ báo cáo rõ ràng. Không cộng hai dạng
thành 48 câu hỏi độc lập để tăng kích thước mẫu.

Hai chế độ thời gian cũng không tạo hai tập tài chính độc lập. Chế
độ hiện tại khảo sát nguồn đang có; PiT strict kiểm điều kiện khả
dụng theo thời gian của đúng phiên bản. Cohort strict hiện bằng 0,
nên kết quả không có context ở chế độ này phản ánh điều kiện dữ
liệu chưa đáp ứng, chưa đo được chất lượng chọn chỉ tiêu trên một
tập nguồn lịch sử đủ điều kiện.

Các câu thiếu context được giữ trong tổng 24 câu của mỗi mode. Lượt
model không được gọi không nằm trong mẫu số inference hợp lệ. Với
thí nghiệm thứ tự, chỉ context có nhiều hơn một ứng viên mới tạo
biến thiên thứ tự có thông tin. Cách ghi riêng các mẫu số này tránh
đồng nhất độ phủ dữ liệu, độ ổn định lựa chọn và độ đúng câu trả lời.

### 4.2.2. Nhãn tham chiếu

Nguồn đối chiếu do trợ lý biên soạn cho 24 câu được giữ cùng xuất xứ
hỗ trợ. Chưa có nhãn người dùng xác nhận độc lập, vì vậy chương này
không báo semantic accuracy, precision/recall của trích xuất hoặc
độ chính xác dự báo tài chính. Các phản hồi model có nguồn không
được tự dùng làm đáp án tham chiếu cho chính model đó.

Kết quả cũ gồm 8 câu có nhận định vượt kiểm tra trích dẫn, 15 câu từ
chối và một lượt đầu ra chưa hợp lệ. Đây là trạng thái của batch
trên ngữ cảnh cố định, không phải 8 câu đúng, 15 câu sai và một câu
bỏ qua. Kiểm trích dẫn chỉ xác nhận một phần điều kiện nguồn.

## 4.3. Độ phủ chuẩn bị ô PDF

Artifact chuẩn bị theo panel v0.11 có 96 hàng: hai dạng câu hỏi,
hai mode, mỗi tổ hợp 24 case. Với câu gốc ở chế độ hiện tại, 6/24
câu có ứng viên; với biến thể bổ sung năm, 10/24 câu có ứng viên.
Các đếm này được ghim ở metadata của nhánh chuẩn bị, không đoán từ
việc giao diện có hiển thị một trang PDF.

| Điều kiện | Số câu có context / tổng câu | Diễn giải được phép |
|---|---:|---|
| Câu gốc, hiện tại, parser v0.11 | 6/24 | Độ phủ chuẩn bị theo policy hiện có |
| Bổ sung năm 2024, hiện tại, parser v0.11 | 10/24 | Độ phủ sau khi làm rõ kỳ của câu hỏi |
| Bổ sung năm 2024, PiT strict | 0/24 | Chưa có nguồn qua điều kiện thời gian/phiên bản |

Không coi chênh lệch 6 và 10 là cải thiện accuracy bốn câu. Biến
thể đầu vào đã cung cấp thêm thông tin và chưa có nhãn độc lập.
Tương tự, parser theo panel phục hồi ứng viên cho một số trang đặt
bảng cạnh nhau nhưng một ô đủ locator vẫn có thể là thành phần tài
sản, chỉ tiêu trung gian hoặc dòng tiền khác loại câu hỏi cần.

Các kết quả cho thấy chuẩn bị bằng chứng là một nút thắt riêng với
model. Nếu câu không có context đủ điều kiện, việc tăng số lượt sinh
không bổ sung được một ô đã bị thiếu. Cần phân biệt thiếu tài liệu,
không nhận diện được bảng, thiếu năm/đơn vị/phạm vi và câu hỏi cần
nhiều phần nội dung thay vì chỉ một ô.

## 4.4. Lựa chọn ô bằng Qwen local

Batch `prepared-cell-selection` nhận 48 hàng từ biến thể bổ sung
năm: 24 hiện tại và 24 strict. Mỗi câu có context sử dụng tối đa
một lượt sinh để chọn mã ô. Giá trị, đơn vị và locator được lấy từ
context gốc sau khi kiểm mã, không dùng số do model tự ghi lại.

Ở chế độ hiện tại có 10 lượt gọi model và 10 lựa chọn, còn 14 câu
không gọi do thiếu context. Trong mode strict, 24 câu không gọi
model. Mười lựa chọn vẫn ở trạng thái cần đối chiếu; không có fact
được duyệt hoặc dự báo được phát hành từ kết quả này.

Đặc điểm cần khảo sát là cả mười lựa chọn ban đầu đều có mã hiển
thị C1. Nếu context đã được xếp theo mức liên quan, chọn C1 có thể
phản ánh thứ hạng đầu vào; riêng hiện tượng này chưa đủ chứng minh
model chỉ chọn vị trí đầu hoặc hiểu đúng chỉ tiêu. Vì vậy, nhánh
tiếp theo giữ bằng chứng nhưng biến đổi cách trình bày để đo độ ổn
định theo ô nguồn.

## 4.5. Chẩn đoán thứ tự và mã hiển thị

### 4.5.1. Thiết kế so sánh

Ba arm là control, đảo danh sách giữ ID gốc và đảo danh sách gán lại
ID theo vị trí. Câu hỏi, model/config, giá trị số, năm, đơn vị,
phạm vi và locator giữ nguyên. So sánh dùng `(version_id, cell_id)`;
giữ cùng mã C1 sau khi gán lại mã không được tính là giữ cùng ô.

Control là một lượt sinh mới, được so với output đã lưu của batch
trước. Hai probe được so với control trong cùng run. Cách làm này
ghi nhận một phần biến thiên giữa lượt sinh và ảnh hưởng của cách
trình bày, nhưng chưa là thiết kế lặp nhiều seed hoặc nhiều lần
chạy để tách đầy đủ mọi nguồn bất định.

Run có 48 source cases, 144 trial và 26 lượt sinh thực tế. Hai
context một ô chỉ chạy control; bốn trial đảo được ghi skip. Mười
bốn câu hiện tại thiếu context và 24 câu strict không gọi model
trong cả ba arm; 72 trial strict được giữ riêng.

### 4.5.2. Kết quả mô tả

Control giữ cùng ô với lựa chọn trước ở 10/10 câu có lựa chọn.
Trong tám câu nhiều ứng viên, mỗi probe đảo giữ cùng ô với control
ở một câu và đổi ô ở bảy câu. Hai probe đảo chọn cùng ô với nhau
ở 8/8 cặp, dù mã hiển thị được giữ hoặc gán lại.

| Chỉ số trên hai probe đảo | Giữ ID gốc | Gán lại ID |
|---|---:|---:|
| Câu nhiều ứng viên có lựa chọn | 8 | 8 |
| Giữ cùng ô với control | 1 | 1 |
| Đổi ô so với control | 7 | 7 |
| Chọn vị trí đầu trong danh sách mới | 6 | 6 |
| Chọn mã hiển thị C1 | 1 | 6 |

HPG-revenue là câu nhiều ứng viên giữ cùng ô ở cả hai phép đảo.
HPG-assets và VCB-cash có một ứng viên nên không được gán nhãn bất
biến thứ tự. Quan sát này cho thấy độ nhạy với trình bày context
trên bộ phát triển vượt ra ngoài việc trả đúng một chuỗi mã C1.

Không suy rằng bảy câu đổi ô chắc chắn là bảy đáp án sai, hoặc câu
giữ cùng ô chắc chắn đúng. Độ ổn định và độ đúng là hai thuộc tính
khác nhau. Cũng chưa đủ cơ sở kết luận toàn bộ nguyên nhân là thiên
lệch vị trí: cần nhiều lần lặp và đánh giá ngữ nghĩa độc lập để
kiểm tra các giải thích cạnh tranh.

## 4.6. Diễn giải chốt kiểm tra độ tin cậy

Nhánh `guarded-cell-review` bổ sung một quyết định sử dụng lựa chọn
sau khi replay. Nó yêu cầu phép thử thứ tự đủ thông tin, control
khớp lần trước và các arm chọn cùng canonical cell. Tiếp đó, nó
đối chiếu loại báo cáo bằng tiêu đề riêng của vùng bảng và áp các
heuristic về nhãn chỉ tiêu.

Chốt này được phát triển sau khi đã quan sát các lỗi trong bộ case,
nên không được dùng như một bộ phân loại đã đánh giá độc lập. Kết
quả thực chạy được lưu riêng trong
[metadata chốt kiểm tra](../../data/development/guarded-review-v0.1/validation.json).
Số ứng viên qua kiểm tra chỉ thể hiện quyền chuyển sang bước đọc
nguồn; chưa là một ước lượng accuracy.

Lượt phát triển trên 48 hàng không gọi model mới, giữ các đếm sau:

| Chế độ | Qua kiểm tra, chờ đối chiếu | Bị chặn | Chưa có context | Fact đã duyệt |
|---|---:|---:|---:|---:|
| Hiện tại | 1 | 9 | 14 | 0 |
| PiT strict | 0 | 0 | 24 | 0 |

Ứng viên HPG-revenue được giữ để đối chiếu. Bảy ca nhạy thứ tự bị
chặn; hai ca một ô cũng bị chặn vì chưa có phép thử biến thiên có
thông tin. HPG-assets còn cho thấy trường hợp chọn dòng biến động
khoản phải trả trong lưu chuyển tiền tệ cho câu hỏi tài sản/nghĩa
vụ nợ. VCB-cash chứa chỉ tiêu trung gian và nhãn bị cắt. Mỗi câu
có thể mang nhiều lý do, vì vậy tổng số lý do không phải số câu.

Chặn một context một ô là cách xử lý bảo thủ khi chưa có phép thử
thứ tự hữu ích. Chặn loại báo cáo không khớp giúp tách sự xuất hiện
của từ khóa khỏi vai trò của chỉ tiêu. Tuy nhiên, tiêu đề báo cáo
đúng vẫn chưa bảo đảm chọn đúng năm, dấu, phạm vi mẹ/con hoặc đủ
các ý mà câu hỏi yêu cầu. Vì vậy, verified facts vẫn rỗng và đầu
ra dự báo vẫn ABSTAIN ở mọi trạng thái của nhánh này.

## 4.7. Định vị bộ BCTC và giải chỉ tiêu tất định

Chốt kiểm tra ở mục 4.6 hạn chế quyền dùng lựa chọn nhưng không sửa
nguyên nhân. Đọc lại các archive cho thấy phần lớn lỗi nằm trước bước
chọn ô: trang bảng cân đối có cột tiêu đề “Tài sản/Nguồn vốn” hoặc hai
cột ngày cùng năm bị loại; báo cáo in hai trang trên một trang PDF làm
mất nửa phải; nhãn ngắt dòng đặt giá trị ở dòng cuối; ký hiệu
`từ/(cho)` bị hiểu là tỷ lệ; và câu hỏi có nhiều ô cùng hợp lệ khiến
việc chọn một mã ô phụ thuộc thứ tự.

Nhánh `concept-cell-review` thay việc chọn bằng model bằng một hợp đồng
nguồn chung. Parser v0.12 đọc header theo vùng bảng, cột ngày và cột
“Mã số”; bộ định vị chỉ nhận trang có tiêu đề riêng phía trên header
và chọn khối liên tục đầu tiên có đủ ba báo cáo hợp nhất. Danh mục
24 chỉ tiêu theo mẫu biểu của Thông tư 200/2014/TT-BTC và tên chỉ tiêu
tổ chức tín dụng theo Thông tư 49/2014/TT-NHNN yêu cầu mã số và nhãn
cùng khớp khi mẫu có mã số. Các đẳng thức kế toán, chẳng hạn tổng tài
sản bằng tổng nguồn vốn, được kiểm trên cùng cột và đơn vị. Bộ giải
được chạy trên ba thứ tự đầu vào; kết quả khác nhau là lỗi.

Trên cùng 48 hàng, nhánh này không gọi model. Mười hai câu dạng bảng ở
chế độ hiện tại có ứng viên cho cả 18 khía cạnh được hỏi; 19 lượt kiểm
đẳng thức đạt, 4 không áp dụng cho mẫu không có mã số, 1 chưa kiểm được
vì PDF in mã số không khớp công thức trên nhãn. Mười hai câu về tăng
trưởng, kế hoạch, rủi ro và phân khúc được ghi là ngoài phạm vi một
dòng BCTC. Strict vẫn không có nguồn qua gateway.

Các con số này là độ phủ trên tập phát triển, được đạt bằng quy tắc
viết khi đã quan sát chính các case và ba PDF. Nhánh dùng nhiều trang
bảng hơn baseline (tối đa năm trang mỗi câu), nên không phải ablation
cùng chi phí. Ứng viên vẫn cần đối chiếu nguồn độc lập; verified facts
rỗng và dự báo vẫn ABSTAIN. Thiết kế, kết quả và giới hạn được ghi tại
[tài liệu 58](../research/58-concept-statement-resolution.md).

Để kiểm tra ngoài tập đã dùng viết quy tắc, cùng quy tắc v0.1 đã khóa được chạy
trên 75 PDF có lớp chữ của 12 mã theo tiêu chí chọn mẫu đăng ký trước. Chỉ 14
tài liệu tìm được đủ bộ ba báo cáo hợp nhất; trong đó 30 đẳng thức kế toán đạt
và không đẳng thức nào sai, còn nhiều dòng (nhất là doanh thu) chưa giải được.
Phân tích lỗi chỉ ra ba hướng cần một phiên bản mới: bộ nhận đơn vị nhầm “động”
với “đồng”, header “Số cuối năm/Năm nay” không có năm, và dòng tổng phụ có nhãn
lệch dòng số liệu. Kết quả này cho thấy độ phủ trên tập phát triển ở trên không
chuyển nguyên vẹn sang tài liệu khác; xem
[tài liệu 59](../research/59-statement-identity-probe.md).

Phiên bản v0.2 sửa các cơ chế trên và được khóa trước khi chạy nhóm mã giữ lại
đã chia từ trước (BID, PNJ, REE, SSI, TCB). Trên nhóm phát triển, số tài liệu tìm
được bộ BCTC tăng từ 8 lên 23/43; trên nhóm giữ lại chỉ từ 6 lên 9/32, cả ba tài
liệu mới đều của TCB. Không đẳng thức nào sai ở cả hai nhóm, và ba tài liệu 2024
giữ đúng các ô đã giải trước đó. Khoảng cách giữa hai nhóm cho thấy sửa lỗi theo
tài liệu đã xem không tự chuyển sang tài liệu khác: lỗi chính còn lại của nhóm giữ
lại là header không gán được đơn vị. Chi tiết ở
[tài liệu 60](../research/60-statement-resolver-v02.md).

## 4.8. Tái lập và kiểm thử phần mềm

Các archive lưu cấu hình, code hash, nguồn, context, payload và kết
quả phù hợp từng nhánh. Replay tính lại xử lý trên PDF và response
được lưu, kiểm file set, hash và kết quả. Lượt replay không gọi model
và không được mô tả như một inference mới đã tái sinh cùng response.

Kiểm thử phần mềm bao phủ các phép đổi thứ tự/ID, ánh xạ canonical
cell, context rỗng, skip context một ô, giới hạn ngân sách, lỗi
runtime và phát hiện sửa archive. Những test làm sai mapping, context,
request, lý do chặn hoặc thêm model activity vào case không được gọi
nhằm kiểm khả năng từ chối dữ liệu không phù hợp với protocol.

Metadata mỗi phiên bản ghi kết quả kiểm thử tại thời điểm phát hành.
Số test tăng phản ánh độ phủ kiểm chứng phần mềm, không phải tăng
độ chính xác nghiên cứu. Các lượt fixture từng thất bại được giữ
trong proof local cùng các lượt đã sửa và đạt; không sửa kết quả
model cũ để làm đẹp bảng tổng hợp.

API xem báo cáo chỉ kiểm seal của bản đăng ký và binding code/policy,
không chạy toàn bộ replay nguồn khi người dùng mở màn hình. Hai thao
tác này có phạm vi bảo đảm khác nhau và được phân biệt trong phản
hồi. Giao diện giúp người đọc xem từng câu và lý do chặn; nó chưa
thay bước xác nhận nguồn độc lập.

## 4.9. Các giới hạn đối với kết luận nghiên cứu

Thứ nhất, bộ case nhỏ và đã dùng để phát triển chính phương pháp.
Chưa có holdout, cấu hình khóa và nhãn độc lập để ước lượng độ đúng
hoặc kiểm định sự khác biệt. Không được suy khả năng tổng quát trên
nhiều ngành và nhiều năm từ ba doanh nghiệp hiện tại.

Thứ hai, corpus lớn theo số tài liệu nhưng độ phủ bằng chứng có cấu
trúc còn hạn chế. Strict cohort bằng 0 làm cho các đếm strict chủ
yếu kiểm hành vi từ chối và quyền truy cập; chúng chưa đánh giá mô
hình trên bằng chứng lịch sử đủ điều kiện.

Thứ ba, kiểm chứng nguồn không loại bỏ kiến thức có thể nằm trong
trọng số model. Các phép thử thứ tự chỉ đo một phần ảnh hưởng của
context; chưa là kiểm định đầy đủ rò rỉ thời gian hoặc benchmark
nhiều model/phần cứng.

Thứ tư, engine giả lập và snapshot giá thật chưa tạo một kết quả
backtest thị trường được xác nhận. Chưa có cơ sở so sánh RAG thông
thường, PiT single-agent và Full PiT-HAF về F1, lợi suất, Sharpe
hoặc drawdown. Các bảng development trong chương này không thay
ma trận ablation đó.

Các cơ sở đối chiếu chính là
[batch ngữ cảnh cố định](../../data/development/evaluation-v0.1/validation.json),
[chuẩn bị theo panel](../../data/development/panel-captions-v0.1/validation.json),
[chọn ô Qwen](../../data/development/prepared-selection-v0.1/validation.json),
[chẩn đoán thứ tự](../../data/development/cell-order-v0.1/validation.json),
[thiết kế chốt kiểm tra](../research/57-guarded-cell-review.md),
[giải chỉ tiêu VAS](../../data/development/concept-review-v0.1/validation.json),
[probe nhất quán kế toán](../../data/development/statement-probe-v0.1/validation.json) và
[bộ giải v0.2](../../data/development/statement-probe-v0.2/validation.json).
Các artifact này cho phép đánh giá những kết quả phát triển đã ghi
nhận, đồng thời xác định rõ phạm vi chưa thể kết luận về toàn bộ đề tài.
