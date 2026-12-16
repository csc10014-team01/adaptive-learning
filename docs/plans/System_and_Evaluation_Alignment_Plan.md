# Kế hoạch đồng bộ hệ thống, rubric và evaluation

Ngày: 16/12/2026. Trạng thái: **đã triển khai luồng code chính; evaluation với model thật còn chờ**.

**Tiến độ code 16/12/2026:** Đã triển khai default grading context, bước cấp mức
riêng, attempt identity, observations tích lũy, joint EAP, cập nhật tự động và UI.
Rubric: `student-answer-v1`. Xem [bàn giao và cách chạy](../report/Automatic_Assessment_Implementation.md).
Evaluation với model thật, nhãn tham chiếu và việc điền kết quả Chapter 4 vẫn
chưa thực hiện trong đợt sửa code này. Reference ngoài tập engine được ghi rõ
unsupported và loại khỏi PCM, không biến thành lỗi học sinh.
Kiểm thử checkout hiện tại: **1008 tests và 14 subtests pass**, không failure/skip.
Đây là kết quả kiểm thử phần mềm, không phải bằng chứng đạt các target chất lượng AI.

Mục tiêu: hoàn thiện luồng **bài làm → verdict và mức rubric → evidence hợp lệ → PCM/EAP tích lũy → hồ sơ → kế hoạch đề tiếp theo**, đồng thời để Chapter 4 chứng minh được từng bước bằng số liệu có thể truy lại.

## 1. Phạm vi và quyết định thiết kế đề xuất

- Hệ thống tự xử lý và cập nhật; giáo viên tùy chọn xem và chỉnh rubric trước khi duyệt đề. Giữ cơ chế duyệt revision đề hiện có. Không cần giáo viên xác nhận mức sau mỗi lần chấm để hệ thống chạy tiếp.
- Mỗi câu đóng góp một observation cho **một kỹ năng chính** trong snapshot. Skill trong nhận xét lỗi không tự trở thành observation bổ sung.
- Giữ verdict CORRECT / INCORRECT / UNCERTAIN để phản hồi; bổ sung observed_level 0–4 để tính PCM. Không chuyển verdict thành mức bằng bảng ánh xạ đơn giản.
- Dùng rubric mức đạt chung, kết hợp tiêu chí toán học của từng câu. Chưa bổ sung điểm thành phần hay điểm tổng bài thi.
- Evidence tích lũy là các observation có dữ liệu gốc, hợp lệ, không trùng. Tính EAP chung từ tập observation của từng kỹ năng; không lấy trung bình mastery của từng câu.
- Chờ xử lý xong lượt chấm mới chốt cập nhật. Bỏ qua câu không đủ căn cứ, lưu lý do, không bổ sung muộn vào cùng lượt. Mức và tập observation đã chốt được giữ nguyên theo chính sách này.
- Giá trị mastery/evidence cũ không có observation gốc được giữ là dữ liệu khởi tạo riêng; không biến chúng thành observation PCM giả.
- Khóa rubric, registry, prompt/model và policy trước đợt evaluation chính thức. Thay phiên bản phải ghi rõ phạm vi cần tính/chạy lại.

## 2. Phân biệt các thang đánh giá

| Khái niệm | Đối tượng | Đầu ra | Vai trò |
|---|---|---|---|
| Rubric chất lượng đề C1–C4 | Đề hệ thống sinh | Điểm chuẩn hóa /100 | Evaluation EG02 |
| Verdict | Bài làm một câu | C / I / U | Phản hồi và AG01 |
| Rubric mức đạt | Bài làm một câu | observed_level 0–4 hoặc null | Observation đưa vào PCM và AG03 |
| Mastery | Một kỹ năng, từ tập observation | theta_eap, posterior_sd, mastery 0–4 | Hồ sơ và planner |

Mức rubric 4 của một câu không đồng nghĩa mastery 4. Thang 100 đánh giá đề không được dùng chấm bài học sinh. Barem điểm trong preview cũ không được trình bày như điểm AI đã cấp.

## 3. Rubric bài làm cần cố định trước khi sửa engine

| Mức | Mô tả đề xuất |
|---|---|
| 0 | Bỏ trống hoặc không thể hiện phần làm đúng liên quan đến yêu cầu câu hỏi. |
| 1 | Có nhận diện, dữ kiện hoặc thiết lập liên quan, nhưng chưa hình thành cách giải phù hợp. |
| 2 | Đã hình thành cách giải phù hợp, nhưng còn lỗi hoặc thiếu sót quan trọng ảnh hưởng tính hợp lệ/tính đầy đủ của lời giải. |
| 3 | Lập luận chính hợp lệ, gần hoàn chỉnh; chỉ còn lỗi cục bộ hoặc thiếu sót nhỏ theo ví dụ đã quy định. |
| 4 | Đúng và đủ căn cứ cho yêu cầu câu hỏi; chấp nhận phương pháp khác và trình bày ngắn gọn hợp lệ. |

Các quy tắc bổ sung phải có trong phiên bản rubric:

- Không đếm số dòng, số bước hay số bước trùng lời giải mẫu để cấp mức.
- Một sai sót số học cục bộ sau lập luận đúng có thể đạt mức 3; lỗi số học nhiều chỗ hoặc làm mất căn cứ của kết quả cần đánh giá theo phạm vi ảnh hưởng. Soạn ví dụ phân biệt 2 và 3.
- Vi phạm điều kiện đếm cốt lõi, chẳng hạn bỏ điều kiện chữ số đầu khác 0, không được gọi là lỗi nhỏ chỉ vì sai ở một dòng. Mức phụ thuộc phần đúng còn được chứng minh.
- Đáp số đúng không bù cho lập luận sai. Chỉ ghi đáp số khi đề yêu cầu lập luận chưa đủ đạt mức 4; mức cụ thể dựa trên evidence thực sự có.
- Lời giải khác mẫu hoặc ngắn gọn nhưng đủ căn cứ có thể đạt mức 4.
- UNCERTAIN, lỗi provider và thiếu cấu hình hệ thống không phải mức 0.
- INCORRECT có thể đi cùng mức 0, 1, 2 hoặc 3. Nếu hai đầu ra mâu thuẫn, ghi lỗi và xử lý theo policy nhất quán đã định; không tự sửa thành mức có lợi.

Tạo tài liệu mới `docs/design/Student_Answer_Rubric.md` có version, định nghĩa mức, các cặp ví dụ sát ranh giới, chính sách thiếu bài và cách xử lý cách giải khác. Dữ liệu tham chiếu của evaluation dùng đúng phiên bản này. Người rà soát rubric là công việc chuẩn bị đánh giá, không phải điều kiện bắt buộc cho mỗi lượt sử dụng ứng dụng.

## 4. Các giai đoạn triển khai

### Giai đoạn 0 — Chốt cấu hình và lưu mốc hiện tại

**Mục tiêu:** có một nguồn mô tả thiết kế thống nhất và mốc đối chiếu trước/sau.

- Ghi commit, model tag/digest, môi trường, dữ liệu, rubric/registry/policy và cấu hình đang dùng. Bảo toàn thay đổi và kết quả cũ.
- Viết decision mới thay thế các phần mâu thuẫn trong W06/W07/W08: nguồn mức tự động, kỹ năng chính, evidence tích lũy, xử lý U và không bổ sung sau chốt.
- Ghi baseline hiện tại gồm: verdict-only, mức gửi riêng qua API, kết quả gần nhất theo kỹ năng. Các con số Chapter 4 cũ chỉ áp dụng cho phiên bản và dữ liệu đã ghi nhận.
- Chọn phạm vi Direct/Indirect của bản cuối. Nếu chưa giải quyết được giữ nghĩa, mặc định dùng Direct và ghi Indirect chưa được xác nhận. Không đổi nhãn lỗi cũ thành đã sửa chỉ bằng cách tắt tính năng.

**Hoàn thành khi:** nhóm có thể trả lời thống nhất hệ thống đang đo gì, rubric nào, observation nào được tính và kết quả nào là lịch sử.

### Giai đoạn 1 — Chuẩn hóa context câu hỏi và registry

**Mục tiêu:** đề đã duyệt có thể đi vào chấm mà không bắt giáo viên nhập lại rubric.

Code cần xem: `src/grading/adapter.py`, `schemas.py`, `src/api/main.py`, các service sinh/duyệt trong `src/exam_generator/`, `src/ui/static/app.js`, `views.js`.

- Tạo grading context mặc định ở server từ nội dung, reference và tiêu chí của câu/template. Lưu cùng immutable revision. UI cho xem/sửa tùy chọn; backend không phụ thuộc việc người dùng mở panel hay sửa trường.
- Phân biệt nguồn context là mặc định hay đã được chỉnh. Context tự sinh vẫn phải được kiểm tra cấu trúc, đáp án hỗ trợ và mapping; không gắn nhãn đã được chuyên gia chứng nhận.
- Duyệt toàn đề và duyệt qua UI mới phải cùng có context hợp lệ. Sửa lỗi luồng duyệt tạo đề approved nhưng không chấm được do thiếu rubric.
- Thay câu xóa context cũ, dựng context cho câu mới và gắn với revision mới. Không tái dùng đáp án/rubric của câu trước.
- Registry được version hóa, có 5 categories cho mức 0–4 và 4 transition thresholds cho mỗi item được hỗ trợ. Skill trong registry phải khớp target_skill_id của snapshot.
- Tham số của template/biến thể phải có quy tắc áp dụng được khai báo rõ; không mặc định mọi biến thể có cùng độ khó chỉ vì chung template.
- Kiểm tra độ phủ registry cho tất cả nguồn có thể được chọn trong phạm vi demo/evaluation. Thiếu cấu hình là lỗi hệ thống được hiển thị rõ; không âm thầm rút khỏi tập chấm để tăng kết quả.
- Kiểm tra preview: đổi nhãn barem cũ thành dự kiến nếu giữ lại, hoặc ẩn khỏi luồng verdict/mức đạt. UI phải nói rõ hệ thống chưa cấp điểm thành phần.

**Hoàn thành khi:** sinh → duyệt với giá trị mặc định → nhập bài → nhận được context đủ dùng; không cần kiểm tra tay. Câu thay thế không mang context cũ.

### Giai đoạn 2 — Tự xác định mức rubric

**Mục tiêu:** có observed_level tự động dựa trên toàn bộ bài làm.

Code cần xem: `src/grading/service.py`, `schemas.py`, `config.py`, `qwen_client.py`; thêm module riêng như `rubric_assessment.py`.

- Giữ engine verdict/lỗi đầu tiên như một chức năng riêng. Thêm bước đánh giá mức đọc toàn bộ bài làm, câu hỏi, reference và rubric chung + tiêu chí riêng.
- Không suy ra mức bằng số bước đúng trong output đã dừng ở lỗi đầu tiên. Có thể tối ưu số lần gọi model sau khi đã có bằng chứng chất lượng; lần triển khai đầu ưu tiên tách để kiểm tra được từng đầu ra.
- Output gồm mức hoặc null, version rubric, lý do ngắn và trích dẫn phù hợp từ bài. Bài trắng được xử lý mức 0 mà không tạo trích dẫn giả.
- Validate JSON, miền mức nguyên 0–4, context/version, nguồn trích dẫn và quy tắc nhất quán. Validation cấu trúc không chứng minh AI đã chấm đúng về toán học.
- U ở verdict hoặc không đủ căn cứ ở bước cấp mức thì bỏ khỏi PCM theo policy đã chọn. Ghi riêng lý do U ngữ nghĩa, timeout và output lỗi.
- Có timeout và ngân sách repair hữu hạn cho bước mới. Ghi thời gian và số call riêng, cộng đầy đủ vào thời gian thực tế.

**Hoàn thành khi:** có bộ test cho bài trắng, mức 0–4, lời giải khác, thiếu lập luận, đáp số đúng nhưng lập luận sai, lỗi số học, timeout và output không hợp lệ. Live evaluation mức rubric là một kiểm tra riêng ở giai đoạn 6.

### Giai đoạn 3 — Lưu evidence và tính PCM tích lũy

**Mục tiêu:** không mất observation cũ và không cộng trùng khi retry/chấm lại.

Code cần xem: `src/grading/store.py`, `pcm.py`, `routes.py`; thêm migration runtime và bài test tích hợp.

- Có submission/attempt ID ổn định cho lần làm thật; job ID chỉ là lần xử lý. Regrade cùng attempt không được trở thành lần làm mới.
- Một observation lưu student, attempt, instance question, source và revision, target skill, observed_level, rubric version, tham số/version registry, nguồn đánh giá và thời điểm.
- Khóa unique theo attempt + question cho observation được chốt; không chỉ theo job. Retry cùng request trả kết quả đã lưu; xung đột mức được báo rõ theo chính sách giữ nguyên.
- Chờ cả lượt chấm xử lý xong, chọn observation hợp lệ rồi chốt trong transaction. Lưu cả câu bị bỏ qua và lý do, để phân biệt chưa cập nhật với không có câu đủ căn cứ.
- Theo từng kỹ năng, lấy các observation tích lũy thuộc phạm vi/version được hỗ trợ, tính joint EAP và SD; evidence_count bằng đúng số observation đã dùng.
- Dùng prior gốc một lần khi tính từ toàn bộ observations. Không vừa đưa posterior cũ làm prior vừa đưa lại evidence cũ.
- Lưu snapshot kết quả để mở lại và giải thích được observation nào đã tạo ra mastery. Không cộng con số evidence từ hồ sơ cũ khi thiếu dữ liệu gốc.
- Khóa version cho đợt evaluation. Không trộn các thang rubric hoặc tham số không tương thích. Nếu cần đổi, có bước chuyển đổi/tính lại được công bố riêng.

**Hoàn thành khi:** 2 lượt có 2 và 3 observation cùng kỹ năng → count 5 và EAP bằng phép tính độc lập trên cả 5; retry/regrade/restart giữ nguyên; lượt mới thật sự được tính thêm; rollback không để cập nhật dở dang.

### Giai đoạn 4 — Tự cập nhật hồ sơ và dùng trong planner

**Mục tiêu:** hệ thống chạy tiếp mà không chờ xác nhận mức từ giáo viên.

Code cần xem: `src/grading/service.py`, `store.py`, `src/api/main.py`, `m3_adapter.py`, planner và UI hồ sơ/chấm.

- Sau lượt chấm, service tự gọi nhánh chốt evidence và assessment. Không yêu cầu gọi PUT xác nhận PCM riêng để hoàn thành luồng tự động.
- Giữ trạng thái chấm và cập nhật năng lực riêng: processing/completed cho chấm; pending/applied/no_eligible_evidence/failed cho cập nhật. Khi lỗi cập nhật, giữ bài và mức đã lưu; retry đúng phần chưa xong mà không tạo observation mới.
- Phục hồi tình huống restart giữa lưu kết quả chấm và cập nhật hồ sơ. Có thể dùng transaction chung hoặc bản ghi pending bền vững; không chỉ gọi cập nhật sau transaction rồi bỏ ngỏ khoảng trống này.
- GET hồ sơ, preview kế hoạch và sinh đề sử dụng cùng tập assessment hiện hành. GET không gọi model hay ghi evidence mới.
- Đối với kỹ năng chưa có PCM mới, giữ dữ liệu khởi tạo và nguồn rõ ràng. Không gộp evidence khởi tạo không có observation vào EAP mới.
- Cập nhật learning_history runtime hoặc mô tả rõ phạm vi lịch sử được planner sử dụng. Không để mastery mới nhưng lịch sử cho cá nhân hóa vẫn chỉ có dữ liệu mẫu mà report tuyên bố đã tận dụng bài mới.
- UI hiển thị mức câu, verdict, số câu dùng/bỏ qua, trạng thái cập nhật và evidence theo kỹ năng. Hiển thị ví dụ: “Đã cập nhật từ 3/5 câu; 2 câu chưa đủ căn cứ.”

**Hoàn thành khi:** ít nhất một kịch bản nhiều lượt chứng minh profile và phân loại kỹ năng thay đổi đúng policy, kế hoạch đề sau lấy dữ liệu mới, restart giữ nguyên và GET không cộng evidence.

### Giai đoạn 5 — Hoàn tất kiểm thử chức năng và tính toán

**Mục tiêu:** biết chính xác bộ phận nào đúng, bộ phận nào còn lỗi.

- Unit: rubric/schema/policy, mapping skill, categories và version, numerical EAP/SD, mastery boundary.
- Integration: toàn luồng; cùng attempt chạy lại; attempt mới; U xen lẫn; tất cả U; bài trắng; thiếu registry; version sai; sai học sinh/revision; crash/restart; transaction rollback; lịch sử và planner dùng cùng profile.
- Tính EAP bằng một chương trình tham chiếu độc lập, không import estimate() của hệ thống. Dùng cùng prior, observation, thresholds và miền tích phân; phương pháp tích phân khác/độ chia mịn hơn có kiểm tra hội tụ. So sánh max absolute difference.
- Test mastery tại dưới/đúng/trên từng cut bằng cách kiểm tra hàm mapping trực tiếp; không phụ thuộc việc tình cờ sinh được một EAP đúng ngưỡng.
- Đặt danh sách test critical trước khi chạy bộ nghiệm thu mới: đúng snapshot/student; không biến lỗi AI thành mức 0; không cộng trùng; đúng EAP/mapping; không mất kết quả khi restart; planner nhận đúng dữ liệu.
- Requirement coverage là mức hoàn tất thực thi các kiểm tra đã lên kế hoạch, không phải tỷ lệ requirement pass. Một test Fail đã chạy đủ vẫn là bằng chứng đã kiểm tra; Partial/Not run chưa hoàn tất xác minh requirement.
- Đối chiếu 47 ca cũ và 7 ca 14/12 để xác định chúng nằm trong hay ngoài bộ 47, tránh đếm trùng. Lưu testcase ID + lần chạy + version, không ghi đè lịch sử.

**Hoàn thành khi:** mọi test critical pass, tỷ lệ pass đạt mục tiêu, không còn Partial trong phần tự nhận đã hoàn tất; mọi kết quả có actual và bằng chứng tương ứng.

### Giai đoạn 6 — Chạy evaluation chính thức trên bản cuối

**Mục tiêu:** có dataset cố định và bảng mục tiêu → phương pháp → kết quả đúng phiên bản.

- Tách bộ development để chỉnh prompt khỏi bộ evaluation giữ riêng. Gợi ý quy mô thực hiện được: 15–20 bài development; khoảng 60–100 bài evaluation, ít nhất 10 câu hỏi thuộc 5 kỹ năng trong phạm vi và có đủ mức 0–4.
- Có bài đúng chuẩn, đúng cách khác, sai tính, sai phương pháp/điều kiện, thiếu lập luận, đáp số đúng nhưng lý luận sai và bỏ trắng. Dành đủ ca cho ranh giới 2–3; không chỉ làm dataset toàn mức 0 và 4.
- Người chấm tạo nhãn verdict, rubric level, lỗi đầu tiên và lý do trước khi chạy. Nhãn gold không được đưa vào prompt. Mong muốn có người thứ hai chấm độc lập và thống nhất khác biệt; nếu chỉ một người, công bố hạn chế, không gọi nhãn là teacher-validated.
- Chạy chính thức một lượt trên toàn bộ tập; chọn trước một subset khoảng 20 bài để chạy tổng cộng ba lần đo độ nhất quán. Số lần lặp không làm tăng số bài độc lập.
- Đánh giá EG bằng đề của cấu hình cuối. Có thể dùng 30 đề để nối với thiết kế cũ; chấm đầy đủ mọi tiêu chí áp dụng, ghi hard-fail và N/A hợp lệ. Không chỉ chọn đề đẹp hoặc loại đề lỗi ra khỏi mẫu chất lượng.
- EG03 kiểm đủ số câu, kỹ năng, phân phối độ khó, policy cá nhân hóa/evidence, rounding/fallback đã công bố; fake dùng xác minh planner, live dùng xác minh luồng thực tế. Không lấy fake làm bằng chứng ngữ nghĩa câu do model viết.
- Chạy PF01 đúng 10 câu, warm-up được định nghĩa trước, một user; ghi cả retry/validate/save. Gợi ý 10 lần thành công sau warm-up và công bố mọi lần thử/thất bại. PF02 dùng request profile hoàn chỉnh và có dữ liệu runtime thực tế; gợi ý ít nhất 30 request, báo max theo định nghĩa cũ, kèm median/p95.
- Bổ sung thời gian chấm/cấp mức/cập nhật toàn lượt dưới dạng chỉ số hỗ trợ; chưa có SLA đã chốt thì báo số đo, không tạo target sau khi biết kết quả.
- PCM microbenchmark giữ thành kết quả thành phần, chạy trên các kích thước evidence, ví dụ 1, 10, 100, 1000 observations/skill, lặp nhiều lượt. Benchmark API/profile không được thay bằng benchmark hàm.

**Hoàn thành khi:** mỗi metric có dữ liệu thô, script/cách tính, tử số/mẫu số, version và kết luận theo target đã chốt trước đợt chạy.

## 5. Metrics đề xuất cho Chapter 4

Giữ 12 metric cũ, sửa định nghĩa bị ảnh hưởng và thêm **hai metric chính AG03, AG04**. Các ngưỡng mới dưới đây là đề xuất kỹ thuật của dự án, không phải chuẩn bên ngoài đã được xác nhận. Chốt trước evaluation chính thức và không hạ ngưỡng để hợp thức hóa kết quả.

| ID | Mục tiêu / cách tính | Target đề xuất |
|---|---|---|
| EG01 | Đề lưu đầy đủ / generation request hợp lệ đã thử; timeout/lỗi/incomplete là unsuccessful | Giữ ≥95% |
| EG02 | Điểm trung bình đề đã chấm đầy đủ theo rubric W06; hard-fail 0; không loại đề xấu. Báo thêm min và số đề đạt ≥80 | Làm rõ: mean ≥80/100, không hard-fail trong mẫu dùng để kết luận đạt |
| EG03 | Đề đáp ứng toàn bộ planning rules / đề hoàn tất được kiểm | Giữ 100%, kiểm đủ quy tắc |
| AG01 | Verdict đúng / mọi bài trong tập tham chiếu đã thử; lỗi xử lý tính không khớp | Giữ ≥90% |
| AG02 | Đúng vị trí hành động lỗi đầu và giải thích / mọi bài tham chiếu có lỗi đầu xác định được đã thử | Giữ ≥90%; tách bài trắng/thiếu bài khỏi lỗi toán có vị trí nếu dùng quy ước riêng |
| AG03, mới | Mức AI bằng mức tham chiếu / mọi bài có reference level trong tập đã thử; null/timeout là không khớp | ≥80% exact agreement |
| AG04, mới | Bài được cấp mức hợp lệ, đủ điều kiện PCM / mọi bài có reference level đã thử | ≥90% coverage |
| SA01 | Ca đúng evidence_count tích lũy / mọi ca đã kiểm; bao gồm retry, regrade, lượt mới và U | Giữ 100% |
| SA02 | Max absolute EAP difference so với reference độc lập trên cùng đầu vào | Giữ ≤0.001 |
| SA03 | Ca mapping mastery đúng / ca kiểm, gồm quanh mọi cut và thiếu evidence | Giữ 100% |
| FT01 | Test Pass hoàn toàn / test đã thử | Giữ ≥95% và tất cả critical pass |
| FT02 | Requirement có toàn bộ planned checks thực thi đầy đủ / requirement trong scope | Giữ 100% |
| PF01 | Mean thời gian 10-question generation thành công sau warm-up, request → save và response đầy đủ | Giữ ≤60 s; báo số lần fail và cấu hình riêng |
| PF02 | Max thời gian profile response đầy đủ trên successful requests | Giữ ≤2 s |

Chỉ số hỗ trợ: sai lệch tuyệt đối mức rubric trên các bài có mức, within-one-level agreement, confusion matrix 0–4, sai lệch có hướng/chấm quá cao, rubric/verdict consistency, U và provider failure riêng, cross-run consistency, alternative-method acceptance, SD reference difference, end-to-end update time.

Không báo MAE hay agreement có điều kiện mà bỏ qua coverage. Với AG03 và AG04, mẫu số phải cố định; trả U hàng loạt không được làm accuracy trông cao. Nếu reference cũng chưa xác định, ghi số ca đó và lý do riêng; không âm thầm loại sau khi xem AI.

SA02 đo đúng phép tính theo cấu hình. AG03 đo khả năng cấp mức theo nhãn. Hai kết quả này chưa chứng minh tham số PCM đã được hiệu chuẩn hay mastery đã phản ánh năng lực thật. Mọi kết luận phải giữ ranh giới đó.

## 6. Sửa report và tài liệu để khớp code

| Phần | Cần thay đổi |
|---|---|
| Chapter 3 / thiết kế | Luồng tự động, rubric levels, joint EAP tích lũy, attempt identity, xử lý U, version và dữ liệu khởi tạo; thay mô tả lấy trung bình mastery từng câu và lấy lượt mới nhất |
| 4.2 Objectives & Metrics | Tách rõ bốn thang; thêm AG03/AG04; cập nhật SA01; định nghĩa mẫu số, hard-fail, N/A và critical tests |
| 4.3 Setup | Model tag/digest, commit, hardware, registry/rubric/prompt version, input counts, nhãn tham chiếu, số người chấm, warm-up, timeout/repair, Direct/Indirect |
| 4.4 Procedures | Ai tạo nhãn, phân chia dev/eval, chấm độc lập, dữ liệu trước/sau hồ sơ, cách tính reference, cách đo timing và xử lý lần thất bại |
| 4.5.1 EG | Dùng đúng model cho từng batch; chấm nốt C2.2; N/A C4.3 chỉ khi thật sự không áp dụng; công bố hard-fail và điểm chuẩn hóa |
| 4.5.2 AG | Giữ verdict/lỗi đầu; thêm bảng mức 0–4, coverage, confusion matrix và consistency; trình bày các lỗi 2–3 và cách giải khác |
| 4.5.3 SA | Tách mô tả distribution khỏi kiểm chứng: số ca, observation, count, EAP reference, mastery boundary, tích lũy/retry và ảnh hưởng planner |
| 4.5.4 FT | Requirement → testcase → actual → outcome; critical định trước; cập nhật ca Partial/Not run; thống nhất 47 và 7 ca bổ sung |
| 4.5.5 Performance | PF01/PF02 đúng định nghĩa; PCM benchmark là subsection thành phần; thêm thời gian luồng chấm nếu hữu ích |
| 4.6 Summary | Mỗi metric đúng target và version; tổng số metric chính thành 14 nếu nhận AG03/AG04; tính lại coverage/achievement theo policy công bố |

Sửa sai EG01 ở bảng tổng kết: 30/30 cũ trong Chapter 4 được mô tả là Qwen 1.7B, không ghi thành 4B. Các baseline khác model/điều kiện không dùng tuyên bố cải thiện trực tiếp.

W06_Rubric.md hiện có đoạn đầu ghi phân bổ 45/35/20 khi C4 N/A, trong khi phần tính điểm phía sau ghi bỏ tiêu chí N/A và chuẩn hóa các trọng số còn lại. Cần thống nhất một policy và version trước khi tính lại EG02; không chọn công thức sau khi biết điểm. N05 dùng 9 tiêu chí cũng phải ghi rõ là bản cũ nếu W06 C1–C4 là bản dùng chính thức.

Tài liệu cần đồng bộ: `W08_AI_Grading_Design_Final.md`, `W08_Exam_and_Grading_Contract.md`, `PCM_System_Integration.md`, `W06_Grading_Data_Model.md`, `W07_Acceptance_and_Demo.md`, các handoff/current-state liên quan và README. Giữ phần lịch sử có ngày/version thay vì sửa như thể chức năng mới đã tồn tại từ tháng 11.

## 7. Hồ sơ bằng chứng cần lưu

Đề xuất thư mục `eval/results/<run_id>/` gồm:

- `run.json`: versions, commit, môi trường, model/options, warm-up, cấu hình, thời gian và nguồn dữ liệu.
- `grading_cases.jsonl`: input, reference label, rubric level, lỗi đầu, nguồn/phiên bản nhãn và phân nhóm. Không chứa gold trong request inference.
- `grading_results.jsonl`: output thực tế, status, level/null, lý do bỏ qua, latency và số call.
- `skill_checks.csv`: các observation được dùng, count expected/actual, EAP/SD expected/actual, mastery expected/actual.
- `functional_results.csv`: requirement, testcase, critical, expected, actual, outcome và link evidence.
- `performance.csv`: cấu hình, kích thước workload, lần thử, elapsed, success/failure và cold/warm.
- `metrics.json` và `summary.md`: cách tính, tử số/mẫu số, target và kết luận. Script tính metric phải dùng dữ liệu thô để bảng report tái tạo được.

Giữ bản input đã ẩn thông tin nhận dạng nếu dùng dữ liệu thật. Không cần dữ liệu cá nhân cho bộ synthetic này.

## 8. Cách viết mục tiêu → thực hiện → kết quả

Mỗi nhóm dùng cùng khung ngắn:

1. **Mục tiêu:** khả năng cần xác minh và phạm vi kết luận.
2. **Cách thực hiện:** dataset, cấu hình/version, ground truth hoặc reference và procedure.
3. **Metric và target:** công thức, mẫu số, lỗi/abstention được xử lý thế nào.
4. **Kết quả:** số thực đo, tử số/mẫu số, Pass/Fail hoặc chưa đủ bằng chứng.
5. **Giải thích:** lỗi điển hình, tác động và giới hạn; không đổi target theo kết quả.

Ví dụ mẫu chưa có số: “Để kiểm tra khả năng tự xác định mức bài làm, chúng tôi dùng rubric X trên N câu trả lời giữ riêng. Mức tham chiếu được tạo trước inference. AG03 tính exact matches/N, trong đó timeout và không cấp mức là non-match. Kết quả là x/N, so với target 80%; AG04 là y/N. Sai khác tập trung ở …”. Không điền số giả để hoàn chỉnh bảng.

## 9. Thứ tự ưu tiên và điều kiện nghiệm thu cuối

Thứ tự: **rubric + metric contract → context/registry → mức tự động → evidence tích lũy → cập nhật/planner/UI → tests → evaluation khóa cấu hình → hoàn thiện report**. Viết phương pháp và testcase song song; điền kết quả sau đợt chạy cuối.

Không cần thêm production infrastructure, retrain model, hiệu chuẩn PCM bằng học sinh thật hay nghiên cứu learning gain để hoàn thành phạm vi prototype này. Các phần đó thuộc giới hạn nếu chưa có dữ liệu/điều kiện thực hiện.

- [ ] Có một phiên bản rubric bài làm chính thức của dự án, ví dụ ranh giới và bộ nhãn giữ riêng.
- [ ] Có context/registry cho toàn bộ câu/template trong phạm vi.
- [ ] Chấm và cập nhật tự động không chờ giáo viên; U/timeout không thành mức 0.
- [ ] Observation tích lũy có dữ liệu gốc, đúng kỹ năng và không trùng qua retry/regrade/restart.
- [ ] Có reference EAP độc lập, test mọi mastery cut và test hồ sơ–planner.
- [ ] Tất cả critical tests pass và các metric được tính từ dữ liệu thô.
- [ ] Kết quả cuối gắn đúng cấu hình/version; kết quả lịch sử tách rõ.
- [ ] Chapter 3, Chapter 4, UI và thiết kế dùng cùng thuật ngữ và quy tắc.

Nếu metric chưa đạt: ghi Fail và lý do; nếu thiếu phép đo: ghi Not evaluated. Hoàn thiện evaluation có nghĩa đã đo đúng và báo đủ, không đồng nghĩa mọi target chắc chắn đạt.
