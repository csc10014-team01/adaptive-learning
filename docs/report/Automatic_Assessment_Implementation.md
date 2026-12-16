# Bàn giao luồng rubric tự động và PCM tích lũy

Ngày 16/12/2026. Integration: `automatic-rubric-cumulative-pcm-v1`.

## Chạy prototype

Trong PowerShell tại repository, với môi trường Python và Ollama đã cài:

```powershell
.\.venv\Scripts\python.exe -m tools.prepare_pcm_registry --synthetic
$env:PCM_REGISTRY_FILE = 'data/runtime/pcm_registry.synthetic.json'
$env:PROFILE_SOURCE = 'm3'
$env:KORO_EXPERIMENTAL_INDIRECT = '0'
.\.venv\Scripts\python.exe -m src.ui
```

Registry do công cụ tạo là tham số synthetic theo độ khó nguồn, có 5 categories,
4 thresholds và 4 mastery cuts. Nó chưa được hiệu chuẩn. Template có cấu hình
riêng cho mỗi kỹ năng chính có thể được chọn. Quy tắc dùng chung tham số của
biến thể template là giả định prototype, không phải kết quả đo độ khó biến thể.
Để kiểm tra coverage một đề export: thêm `--exam path/to/exam.json` khi tạo.
Nếu dùng ngân hàng khác, truyền `--bank` đúng ngân hàng đó. Sau khi chọn registry,
khóa file/version trong đợt evaluation; khởi động lại app khi đổi cấu hình.

Sinh đề, duyệt bằng giá trị mặc định, nhập bài và chấm. Hệ thống trả verdict và
mức đạt riêng cho từng câu, sau đó cập nhật năng lực từ các câu hợp lệ. Không
cần mở panel rubric hoặc gọi API xác nhận PCM. UI ghi rõ barem preview là điểm
dự kiến, mức đạt 0–4 không phải điểm thành phần.

Bước cấp mức bật mặc định. `GRADING_RUBRIC_ENABLED=0` dùng cho replay/debug
verdict-only; chế độ đó không tự tính PCM. `GRADING_RUBRIC_NUM_PREDICT` mặc định
600; mỗi bước dùng timeout và ngân sách repair được cấu hình. Thời gian/call của
bước cấp mức được lưu riêng và cộng vào thời gian xử lý câu.

## API và dữ liệu

- POST job approved nhận thêm `attempt_id` tùy chọn. Cùng student/attempt và cùng
  bài trả job cũ dù đổi idempotency key; thay bài/revision của attempt đã lưu trả
  409 `GRADING_ATTEMPT_CONFLICT`. Alias key cũng được lưu để retry nhất quán.
- Không gửi attempt ID: server dùng hash của student/exam/revision/answers để
  tránh vô tình đếm lại cùng bài. Lượt làm thật mới có đáp án giống lượt cũ cần
  attempt ID mới; UI có nút **Bắt đầu lượt làm mới**.
- `submissions[].rubric_assessment` chứa status, observed_level/null,
  rubric_version, rationale, evidence, reason_code và thời gian/số call.
- `metadata.assessment.state` là pending/applied/no_eligible_evidence/failed;
  not_configured khi không bật registry tự động hợp lệ cho profile M3.
- `metadata.assessment` sau cập nhật chứa số câu dùng/bỏ qua, lý do từng câu,
  kết quả kỹ năng và phiên bản. COMPLETED của chấm không có nghĩa PCM đã applied.
- Khi bật registry tự động, thiếu tham số khớp nguồn/kỹ năng của câu được hỗ trợ
  trả 409 `PCM_CONTEXT_NOT_READY` trước inference/admission; bổ sung cấu hình và
  khởi động lại rồi gửi lại. Thiếu cấu hình không làm mất một lượt bài đã chấm.
- `POST /api/v1/grading/jobs/{job_id}/assessment/retry` thử lại cập nhật lỗi bằng
  dữ liệu đã lưu, không inference lại. Không bổ sung câu U sau khi đã chốt.
- GET profile có `assessment_details`, count tích lũy và lịch sử runtime; preview
  kế hoạch và sinh đề dùng cùng profile lookup. GET không ghi thêm evidence.

Migration thêm các bảng vào grading runtime DB: grading_attempts,
grading_request_keys, assessment_parameters, assessment_observations và
skill_assessments. Không ghi các database nguồn. Ghi observations + estimates +
state nằm trong một transaction; lỗi không để lại phần evidence đã cộng dở.
Completed job còn pending được worker phục hồi khi truy cập grading sau restart.

## Giới hạn cần ghi trong Chapter 4

- Chưa có số đo live cho rubric mới; tests fake không được dùng làm AG03/AG04.
- Engine verdict vẫn giới hạn biểu thức số. Default context giữ nguyên reference
  nhiều phần/ký hiệu không hỗ trợ và đánh dấu unsupported; câu đó chưa kết luận,
  không được giả thành sai hoặc observation 0. Đề vẫn có thể duyệt và các câu
  được hỗ trợ vẫn được xử lý. Coverage phải bao gồm các giới hạn này.
- Câu nhiều kỹ năng chưa có target_skill_id cũng được công bố chưa kết luận;
  hệ thống không chọn bừa một kỹ năng để cập nhật. Cần hoàn thiện annotation
  nguồn để mở rộng phần đánh giá tự động.
- Registry synthetic chỉ phục vụ functional/numerical verification. Nó chưa
  chứng minh statistical calibration hay learning effectiveness.
- Lịch sử tích lũy hiện có trọng số như nhau, chưa mô hình hóa thay đổi năng lực
  theo thời gian hay phụ thuộc giữa các lần làm lặp cùng câu.
- Lịch sử lỗi runtime gắn với source ID. Planner hiện ưu tiên lịch sử câu ngân
  hàng; ID template trong lịch sử có thể được cảnh báo chưa có trong ngân hàng,
  chưa chứng minh cá nhân hóa theo mọi biến thể template đã làm.
- Chưa triển khai chuyển đổi lịch sử giữa các phiên bản registry/rubric hoặc
  sửa mức của một attempt đã chốt. Dữ liệu cũ thiếu observations không được nhập
  vào EAP dưới dạng evidence giả.

## Kiểm thử

Xác minh toàn repository ngày 16/12/2026:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --maxfail=1 --basetemp=.pytest_tmp_mira/alignment-verified
```

Kết quả: **1008 passed, 14 subtests passed**, không failure/skip; 176.85 giây.
Có một cảnh báo deprecation Starlette/httpx hiện hữu. `git diff --check` đạt.
Số liệu này là kiểm thử phần mềm trên checkout hiện tại, không thay cho kết quả
AG01/AG03/AG04 với model thật hoặc nhãn tham chiếu của Chapter 4.

Đợt double-check tiếp theo cùng ngày, sau khi sửa deadline live smoke để bao gồm
bước cấp mức: **1009 tests và 14 subtests pass**, 0 failure/skip (55.87 giây).
Đối chiếu số liệu riêng bằng `python -m tools.recheck_assessment`: SA01 đạt
12/12, SA02 đạt 25/25 với max error 2.22e-16, SA03 đạt 13/13; 30 profile requests
qua HTTP localhost có max 0.0362 giây. Chi tiết ở `output/evaluation-recheck/`.
Đợt này không có inference 4B mới; AG03/AG04 vẫn chưa được đánh giá chất lượng.

`tests/integration/test_automatic_assessment.py` bao gồm phép tính tham chiếu
Simpson độc lập cho EAP/SD, mọi mastery cut, pipeline default approval, hai lượt
tích lũy, regrade/retry, profile/planner, U/blank, rollback và restart pending.
Các replay verdict được chạy riêng với rubric_enabled=False để tiếp tục bảo vệ
engine cũ; test luồng tự động chạy với rubric bật mặc định và model transport giả.

Đọc [rubric chính thức của phiên bản](../design/Student_Answer_Rubric.md) và
[quyết định thiết kế](../decisions/ADR-005-automatic-rubric-cumulative-assessment.md).
