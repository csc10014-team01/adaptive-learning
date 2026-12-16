# MIRA — Mastery-Informed Review Assistant

**Trợ lý tạo đề luyện tập và đánh giá bài làm cho giáo viên Toán lớp 10.**

MIRA sử dụng hồ sơ kỹ năng để lập kế hoạch ôn tập Đại số tổ hợp, kết hợp ngân hàng câu hỏi, template và Qwen chạy cục bộ để tạo đề. 

[Khởi động nhanh](#khởi-động-nhanh) · [Luồng sử dụng](#luồng-sử-dụng) · [Kiến trúc](#kiến-trúc) · [API](#api) · [Kiểm thử](#kiểm-thử)

## Chức năng chính

| Chức năng | Phạm vi hiện tại |
|---|---|
| Hồ sơ học sinh | Xem danh sách, tìm kiếm, lọc và theo dõi mastery, số bằng chứng đánh giá và lịch sử sẵn có. |
| Luyện tập cá nhân hóa | Lập kế hoạch theo từng kỹ năng; phân biệt thiếu dữ liệu với kỹ năng yếu và chọn câu theo mức độ thành thạo. |
| Đề theo cấu trúc | Tạo đề theo số câu và phân phối độ khó do giáo viên đặt, không sử dụng mastery cá nhân để phân bổ. |
| Duyệt và thay câu | Xem đáp án và các bước giải, thay câu khi cần, sau đó lưu phiên bản đề bằng nút Duyệt & Giao đề. |
| Chấm bài bằng AI | Nhập bài làm, theo dõi tiến độ, xem kết luận và phản hồi từng câu, tải JSON và mở lại kết quả đã lưu. |
| Ước lượng kỹ năng | Sau khi chấm, hệ thống tự xác định mức rubric cho các câu đủ căn cứ và dùng PCM/EAP để cập nhật số minh chứng tích lũy và mastery theo kỹ năng. |

Đây là ứng dụng giáo viên chạy local với hồ sơ học sinh mẫu. Phiên bản hiện tại chưa có tài khoản học sinh, nộp bài trực tiếp hoặc điểm số do AI chấm. Kết quả AI vẫn cần được giáo viên rà soát.

## Khởi động nhanh

### 1. Cài môi trường

Cần **Python 3.11+**. Ollama chỉ cần khi chạy suy luận AI; Node.js là tùy chọn để chạy các bài kiểm thử JavaScript. Giao diện dùng HTML/CSS/JavaScript và được phục vụ cùng backend, không cần bước build frontend.

Từ thư mục gốc của repository, chạy trong **PowerShell**:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Mở giao diện không cần model

```powershell
.\.venv\Scripts\python.exe -m src.ui --fake
```

Ứng dụng tự mở trình duyệt tại **http://127.0.0.1:8000/** và kết nối bằng teacher access token tạm. Có thể xem hồ sơ, lập kế hoạch và sinh đề bằng dữ liệu nguồn cùng template mà không gọi Qwen.

**`--fake` chỉ tắt suy luận AI khi sinh đề.** Chấm bài có nội dung vẫn cần Ollama; chế độ này không kiểm chứng chất lượng diễn đạt hoặc chấm bài của model thật.

### 3. Chạy demo với Qwen và PCM

Sau khi cài môi trường Python ở mục 1, cài Ollama và tải model nếu máy chưa có:

```powershell
ollama pull qwen3:4b-q4_K_M
```

Nếu Ollama chưa chạy, mở một cửa sổ PowerShell riêng, chạy `ollama serve` và giữ cửa sổ đó mở.

Trong PowerShell tại thư mục gốc của repository (`MIRA/adaptive-learning`), chạy cả khối sau:

```powershell
if (-not (Test-Path 'data/runtime/pcm_registry.synthetic.json')) {
    .\.venv\Scripts\python.exe -m tools.prepare_pcm_registry --synthetic
}

$env:QWEN_MODEL = 'qwen3:4b-q4_K_M'
$env:GRADING_MODEL = 'qwen3:4b-q4_K_M'
$env:GRADING_RUBRIC_ENABLED = '1'
$env:PCM_REGISTRY_FILE = (Resolve-Path 'data/runtime/pcm_registry.synthetic.json').Path

.\.venv\Scripts\python.exe -m src.ui
```

Launcher tự mở MIRA tại **http://127.0.0.1:8000/**. Giữ PowerShell mở trong khi sử dụng và nhấn **Ctrl+C** để dừng ứng dụng.

Sau khi chấm, hệ thống tự dùng các mức rubric hợp lệ để ghi nhận minh chứng và tính lại mastery theo kỹ năng bằng PCM. Khi trạng thái cập nhật là `applied`, mở lại **Hồ sơ học sinh** để xem kết quả.

Registry tạo bằng `--synthetic` chứa tham số giả lập dành cho demo và chưa được hiệu chuẩn bằng dữ liệu học sinh thật.

## Luồng sử dụng

1. **Chọn học sinh:** mở hồ sơ để xem mastery từng kỹ năng và mức độ đầy đủ của dữ liệu.
2. **Tạo đề:** chọn luyện tập cá nhân hóa hoặc đề theo cấu trúc, đặt số câu từ 1–10 và thời lượng. Với chế độ cá nhân hóa, planner quyết định phân phối độ khó.
3. **Xem lại và giao đề.** Xem đáp án và các bước giải, thay câu nếu cần, rồi bấm **Duyệt & Giao đề**.
4. **Nhập và chấm bài.** Bấm **Mở trang chấm bài**, nhập bài làm của học sinh rồi bấm **Bắt đầu chấm**.
5. **Xem kết quả và cập nhật hồ sơ.** Xem kết luận từng câu và nhận xét chung. Khi PCM cập nhật xong, mở lại **Hồ sơ học sinh** để xem số minh chứng và mastery theo kỹ năng.

### Hiểu đúng trạng thái

| Trạng thái | Ý nghĩa |
|---|---|
| `CORRECT` | Bộ chấm chấp nhận lời giải là đúng theo các kiểm tra hiện có. |
| `INCORRECT` | Bộ chấm xác nhận có lỗi hoặc thiếu phần giải bắt buộc; bài để trống cũng được xử lý theo quy tắc này. |
| `UNCERTAIN` | Chưa đủ căn cứ để kết luận, hoặc xảy ra lỗi model/dịch vụ; cần giáo viên xem xét. |
| `COMPLETED` | Lượt chấm đã xử lý và lưu hết các câu; vẫn có thể chứa kết quả `UNCERTAIN`. |

**Duyệt đề và đánh giá chất lượng là hai việc khác nhau.** Quality Gate chỉ trả `PASS` khi chấm đủ các tiêu chí áp dụng, đạt ít nhất 80/100 và không có lỗi chặn. Chính sách hiện tại cho phép giáo viên duyệt thủ công đề `NEEDS_REVIEW`; thao tác đó không tự biến kết quả chất lượng thành `PASS`.

Thay từng câu tạo revision mới và yêu cầu duyệt lại. Tạo lại toàn đề thích ứng ưu tiên nguồn khác khi phù hợp, nhưng có thể dùng lại nguồn nếu thiếu lựa chọn; đề trước vẫn được giữ. Grading luôn sử dụng đúng revision đã duyệt.

## Kiến trúc

```mermaid
flowchart LR
    Teacher["Giáo viên"] --> UI["Web UI"]
    UI --> API["FastAPI Backend"]
    API --> Sources[("SQLite nguồn<br/>Hồ sơ · Câu hỏi · Template")]
    API <--> Qwen["Ollama / Qwen"]
    API <--> Runtime[("SQLite runtime<br/>Đề · Bài làm · Kết quả · PCM")]
```

Backend gồm planner, generator, dịch vụ grading và bộ ước lượng PCM/EAP. Các thành phần chạy trong một ứng dụng; giao diện và API dùng chung địa chỉ.

- **Lập kế hoạch:** evidence bằng 0 → `NO_DATA`; 1–2 → `PARTIAL`. Từ 3 evidence, mastery dưới **2/4** → `WEAK`, từ **2/4** → `ACHIEVED`. Thiếu evidence không được coi là kỹ năng yếu.
- **Sinh đề thích ứng:** ưu tiên template phù hợp cho mức Nhận biết/Thông hiểu trong các ràng buộc kế hoạch, dùng Question Bank cho các vị trí còn lại hoặc làm nguồn thay thế. Backend tạo tham số, tính đáp án và giữ nguyên câu ngân hàng; Qwen hỗ trợ diễn đạt câu template.
- **Chấm bài:** model đề xuất kết luận; backend đối chiếu bằng chứng với bài gốc và kiểm tra các phép tính được hỗ trợ. Cho phép tối đa một lượt repair khi phù hợp và báo lỗi đầu tiên đã xác nhận.
- **Cập nhật mastery:** Sau khi chấm, hệ thống lưu mức rubric của từng câu. PCM/EAP dùng các minh chứng hợp lệ đã tích lũy theo từng kỹ năng để tính lại mastery. Câu UNCERTAIN không tạo minh chứng PCM.

### Dữ liệu và lưu trữ

| Vị trí mặc định | Nội dung | Cách sử dụng |
|---|---|---|
| `data/sample/dataset/question_bank.db` | Câu hỏi, đáp án, kỹ năng và template | Ứng dụng đọc dữ liệu nguồn. |
| `data/sample/memory/student_profiles_sample.db` | Hồ sơ học sinh mẫu và lịch sử ban đầu | Ứng dụng đọc dữ liệu nguồn. |
| `data/runtime/exams.db` | Đề, rubric và các revision | Ghi trong quá trình sử dụng. |
| `data/runtime/grading.db` | Bài làm gốc, lượt chấm, kết quả chấm, minh chứng tích lũy và kết quả PCM. | Ghi trong quá trình sử dụng. |

Launcher dùng SQLite cả khi chạy `--fake`. Dữ liệu runtime được tách khỏi database nguồn và đã được Git bỏ qua. Sau khi khởi động lại, kết quả hoàn tất vẫn đọc được; lượt chấm đang chờ hoặc đang chạy được đánh dấu `INTERRUPTED`, không tự tiếp tục.

### Cấu trúc repository

```text
src/
├── api/                 # FastAPI, schema công khai, tích hợp và lưu đề
├── ui/                  # Launcher, routes và giao diện giáo viên
├── exam_generator/      # Planner, chọn nguồn, template, Qwen và Quality Gate
├── grading/             # Engine chấm, worker, lưu kết quả và PCM/EAP
└── assessment/          # Các tiện ích truy xuất dữ liệu
config/                  # Cấu hình cách diễn đạt và quan hệ kỹ năng
data/sample/             # Database nguồn và dữ liệu minh họa
docs/                    # Thiết kế, API, quyết định và báo cáo kỹ thuật
tests/                   # Unit, integration và kiểm thử JavaScript
tools/                   # Kiểm tra tích hợp và chạy thực nghiệm
eval/                    # Bộ đánh giá và kết quả thực nghiệm
```

Luồng sinh đề tích hợp nằm trong `src/exam_generator/`. Các module sinh đề cũ ở `src/adaptation/`, `src/ai/`, `src/orchestration/` và `src/validation/` vẫn được giữ trong repository; không nên nhầm chúng với pipeline mà API thích ứng đang gọi.

## Cấu hình

Ứng dụng đọc **biến môi trường của process**, không tự nạp `.env`. Các thiết lập chính:

| Biến | Giá trị / hành vi mặc định |
|---|---|
| `API_TEACHER_TOKEN` | Launcher tự tạo token tạm nếu chưa đặt; cần đặt khi chạy `--no-browser` hoặc API trực tiếp. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` |
| `QWEN_MODEL` / `GRADING_MODEL` | `qwen3:4b-q4_K_M`; cấu hình riêng cho sinh đề và chấm bài. |
| `QWEN_TIMEOUT_SECONDS` / `QWEN_MAX_ATTEMPTS` | 45 giây mỗi lần gọi / tối đa 2 lần thử cho một yêu cầu diễn đạt. |
| `EXAM_TIMEOUT_SECONDS` | 180 giây cho quá trình sinh đề. |
| `GRADING_TIMEOUT_SECONDS` / `GRADING_MAX_REPAIRS` | 120 giây mỗi lần gọi model / tối đa 1 lượt repair. |
| `M3_QUESTION_DB` / `M3_STUDENT_DB` | Hai database nguồn trong bảng lưu trữ ở trên. |
| `EXAM_DB` / `GRADING_DB` | `data/runtime/exams.db` / `data/runtime/grading.db` |
| `KORO_EXPERIMENTAL_INDIRECT` | Launcher bật thử nghiệm Indirect nếu chưa đặt biến; dùng `0` để tắt cách diễn đạt thử nghiệm. |
| `SKILL_RELATIONSHIPS_FILE` | Tùy chọn; trỏ tới cấu hình có danh mục kỹ năng khớp dữ liệu nguồn. |
| `PCM_REGISTRY_FILE` | Tùy chọn; đường dẫn JSON chứa phiên bản tham số PCM, rubric categories, item thresholds và bốn ngưỡng mastery. |
| `GRADING_RUBRIC_ENABLED` | `1`: thêm mức đạt 0–4; dùng `0` cho replay/debug verdict-only. |
| `GRADING_RUBRIC_NUM_PREDICT` | `600`: ngân sách token cho bước đánh giá mức trên toàn bộ bài làm. |

Khi có registry tương thích và sử dụng hồ sơ M3, hệ thống tự ghi nhận minh chứng hợp lệ và tính lại mastery bằng PCM sau khi chấm. Xem [Chạy demo với Qwen và PCM](#3-chạy-demo-với-qwen-và-pcm) để tạo registry và khởi động ứng dụng.

Xem thêm [chi tiết luồng rubric tự động và PCM tích lũy](docs/report/Automatic_Assessment_Implementation.md).

Indirect có thể làm thay đổi nghĩa toán học dù đầu ra vượt qua kiểm tra tự động. Khi muốn tắt chế độ thử nghiệm:

```powershell
$env:KORO_EXPERIMENTAL_INDIRECT = '0'
.\.venv\Scripts\python.exe -m src.ui
```

**PCM/EAP là tích hợp tùy chọn qua API**, chưa có màn hình xác nhận mức rubric. Cần registry phù hợp với nguồn câu hỏi và `PROFILE_SOURCE=m3`. Tham số và ngưỡng mastery chưa được hiệu chỉnh bằng dữ liệu học sinh thật. Xem [thiết kế tích hợp và ví dụ PCM](docs/report/PCM_System_Integration.md) và [test tích hợp](tests/integration/test_pcm.py).

Các tùy chọn grading bổ sung nằm trong [`GradingConfig`](src/grading/config.py); danh sách biến tham khảo ở [`.env.example`](.env.example).

## API

Swagger UI: **http://127.0.0.1:8000/docs**. Các endpoint dữ liệu yêu cầu `Authorization: Bearer <teacher_token>`. Trên Swagger, chọn **Authorize** và nhập token của process đang chạy.

Để chạy API trực tiếp với dữ liệu SQLite và backend Qwen, đặt cấu hình rõ ràng trước khi khởi động:

```powershell
$env:API_TEACHER_TOKEN = Read-Host 'Teacher access token'
$env:EXAM_BACKEND = 'qwen'
$env:PROFILE_SOURCE = 'm3'
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Chạy **một application worker** cho dịch vụ grading. Khác với launcher, API trực tiếp mặc định dùng backend `fake` và hồ sơ `json` nếu không đặt hai biến trên; fake API không cấu hình `EXAM_DB` sẽ lưu đề trong memory.

| Endpoint | Mục đích |
|---|---|
| `GET /api/v1/students` | Danh sách học sinh. |
| `GET /api/v1/dashboard?period=this_week&grade_level=10` | Tổng hợp dashboard; `period` nhận `this_week`/`last_week`, bỏ `grade_level` để lấy tất cả lớp. |
| `GET /api/v1/students/{id}/profile` | Hồ sơ kỹ năng và lịch sử sẵn có. |
| `POST /api/v1/exams/plan` | Xem kế hoạch; không gọi Qwen và không lưu đề. |
| `POST /api/v1/exams/generate` | Tạo và lưu đề nháp. |
| `GET /api/v1/exams/{id}` | Mở lại đề. |
| `POST /api/v1/exams/{id}/approve` | Duyệt revision và lưu grading context đã rà soát. |
| `POST /api/v1/exams/{id}/questions/{qid}/regenerate` | Thay câu, tạo revision mới cần duyệt. |
| `GET /api/v1/exams/{id}/grading-context?revision=N` | Lấy thông tin nhập bài cho đúng revision đã duyệt. |
| `POST /api/v1/grading/jobs` | Tạo lượt chấm; phản hồi HTTP 202. |
| `GET /api/v1/grading/jobs` | Xem lịch sử; hỗ trợ lọc bằng `exam_id`. |
| `GET /api/v1/grading/jobs/{job_id}` | Xem tiến độ và kết quả từng câu đã lưu. |
| `GET /api/v1/grading/jobs/{job_id}/result` | Lấy kết quả khi job đã `COMPLETED`. |
| `PUT /api/v1/grading/jobs/{job_id}/pcm` | Gửi mức rubric thủ công cho luồng cũ. Route được đăng ký khi có registry PCM. |
| `POST /api/v1/grading/jobs/{job_id}/assessment/retry` | Thử lại cập nhật năng lực từ kết quả chấm đã lưu. |

Dashboard đọc hồ sơ kỹ năng hiện tại (gồm kết quả PCM đã lưu), đề đã duyệt/giao và các lượt chấm hoàn tất.
“Hoàn thành ôn tập” là số học sinh đã chấm xong tất cả đề được giao trong tuần đã chọn / số học sinh được giao đề trong tuần đó.
Biểu đồ đếm học sinh có bài được chấm xong mỗi ngày, kể cả bài giao từ tuần trước; mỗi học sinh chỉ tính một lần/ngày.
Chấm lại cùng revision không tạo thêm lượt hoàn thành. Tuần tính từ thứ Hai đến Chủ nhật theo giờ Việt Nam.
“Cần hỗ trợ”, kỹ năng cần củng cố và danh sách cần quan tâm dùng hồ sơ hiện tại, không lọc theo tuần:
cùng tiêu chí planner (tối thiểu 3 bằng chứng/kỹ năng, mastery dưới 2/4).
Các bài trong dữ liệu hồ sơ mẫu không có ngày giao/chấm chuẩn hóa nên không được tính vào tiến độ tuần.
UI cập nhật khi mở dashboard, quay lại tab, bấm Làm mới hoặc mỗi 30 giây khi dashboard đang hiển thị.
Cập nhật kỹ năng sau chấm cần cấu hình PCM như hướng dẫn ở trên; nếu chưa bật, dashboard hiển thị thông báo.

Ví dụ body cho `/exams/plan` hoặc `/exams/generate` với hồ sơ mẫu `ST001`:

```json
{
  "student_id": "ST001",
  "generation_mode": "adaptive",
  "selected_topic_ids": ["combinatorics"],
  "total_questions": 4,
  "duration_minutes": 45
}
```

Với `adaptive`, **bỏ `difficulty_distribution` hoặc gửi `null`**. Với `default_blueprint` hoặc `standard`, trường này là bắt buộc và tổng bốn tỷ lệ phải bằng 100.

Duyệt và thay câu cần `expected_revision`; thao tác với revision cũ bị từ chối. Grading dùng `idempotency_key`: cùng key và cùng nội dung trả job cũ, cùng key nhưng khác nội dung trả 409. Chi tiết payload và luồng duyệt/chấm nằm trong [API contract](docs/api/W08_Exam_and_Grading_Contract.md).

## Kiểm thử

Chạy bộ test Python từ repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Nếu có Node.js, có thể chạy riêng các kiểm thử UI:

```powershell
node tests/ui/teacher_review.test.cjs
node tests/ui/teacher_workflow.test.cjs
node tests/ui/grading.test.cjs
```

Các test JavaScript cũng được gọi từ pytest khi Node.js có sẵn; nếu thiếu Node, các test tương ứng được bỏ qua. Phần lớn test backend dùng fake model hoặc phản hồi ghi sẵn, không yêu cầu Ollama.

Để kiểm tra grading với model thật sau khi cấu hình Ollama:

```powershell
.\.venv\Scripts\python.exe tools/run_grading_smoke.py --live
```

Test tự động kiểm chứng logic, hợp đồng API và lưu trữ; không thay thế đánh giá toán học của giáo viên hoặc phép đo hiệu năng với model thật.

## Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| Không mở được cổng 8000 | Thêm `--port 8001` vào lệnh launcher. |
| UI yêu cầu token sau khi tải lại trang | Nhập token đã cấu hình, hoặc mở lại ứng dụng bằng launcher để nhận phiên kết nối mới. |
| Không kết nối được Ollama / không tìm thấy model | Kiểm tra dịch vụ Ollama, chạy `ollama list` và đối chiếu chính xác tag với `QWEN_MODEL`, `GRADING_MODEL`. |
| `GRADING_CONTEXT_NOT_READY` | Rà soát reference và rubric. Với snapshot cũ thiếu grading context, tạo bản nháp mới rồi duyệt lại. |
| `EXAM_REVISION_CONFLICT` | Tải lại đề mới nhất trước khi duyệt hoặc thay câu. |
| `INSUFFICIENT_QUESTION_BANK` | Xem cảnh báo thiếu nguồn; thử giảm số câu hoặc điều chỉnh cấu hình đề. |
| `PCM_NOT_CONFIGURED` hoặc không có route PCM | Kiểm tra `PCM_REGISTRY_FILE` và `PROFILE_SOURCE=m3`, rồi khởi động lại backend. |

## Tài liệu kỹ thuật

- [Tích hợp hồ sơ, grading và PCM/EAP](docs/report/PCM_System_Integration.md)
- [API sinh đề, duyệt và chấm bài](docs/api/W08_Exam_and_Grading_Contract.md)
- [Rubric chất lượng đề](docs/notes/W06_Rubric.md)
- [Thiết kế AI grading](docs/design/W08_AI_Grading_Design_Final.md)
- [Tích hợp Exam Generator](docs/report/finalized_generator_integration.md)
- [Quyết định thiết kế](docs/decisions/)
- [Dữ liệu hồ sơ mẫu](data/sample/memory/USAGE.md)

Các tài liệu bàn giao ghi lại trạng thái tại từng giai đoạn; khi phát triển, đối chiếu schema và cấu hình trong code hiện tại.
