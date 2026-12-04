# adaptive-learning

## Backend cá nhân hóa MVP — M3 + rule-based + Qwen

### Mở giao diện thử tạo đề

Từ thư mục `adaptive-learning`, chạy:

```powershell
.\.venv\Scripts\python.exe -m src.ui
```

Lệnh này chạy FastAPI tại `http://127.0.0.1:8000/`, tạo teacher token tạm nếu chưa
cấu hình và tự mở giao diện trong trình duyệt. UI đọc danh sách hồ sơ M3, cho
chọn số câu/chế độ/độ khó, xem kế hoạch, tạo đề, mở lại đề theo ID và tải JSON.
Đáp án, lời giải và rubric nằm trong phần mở rộng ở mỗi câu. Nội dung toán học
hiện hiển thị nguyên văn; chưa có bộ render LaTeX riêng.

Hồ sơ sample hiện có đủ 7 kỹ năng mỗi học sinh, với mastery/evidence giả lập đa
dạng để test. Thử ST001 (một skill yếu), ST003 (hai skill yếu), ST008 (đã thành
thạo), ST009 (thiếu dữ liệu một phần) và ST011 (chưa có evidence). Chọn Adaptive
và bấm **Xem kế hoạch**. Danh sách đầy đủ, nguồn fixture và cách seed có backup:
[hướng dẫn hồ sơ mẫu](data/sample/memory/USAGE.md).

Tạo đề thật cần Ollama chạy cùng model `qwen3:4b-q4_K_M` (hoặc `QWEN_MODEL` đã cấu hình).
Để thử giao diện ngay mà không gọi model:

```powershell
.\.venv\Scripts\python.exe -m src.ui --fake
```

Demo vẫn đọc 20 hồ sơ M3 nhưng chỉ ghép câu nguồn, không thực hiện cá nhân hóa
trong bước tạo đề; UI ghi rõ chế độ demo. Xem kế hoạch vẫn gọi rule-based planner.
Launcher lưu đề và revision vào `data/runtime/exams.db`, kể cả với `--fake`.
Tắt server bằng Ctrl+C. API fake khởi tạo trực tiếp vẫn có thể dùng memory store
nếu không truyền `exam_db` hoặc cấu hình `EXAM_DB`.

### Luồng giáo viên: sinh → duyệt → chấm → mở lại kết quả

1. Mở hồ sơ học sinh trong UI mới, cấu hình và tạo đề.
2. Xem câu hỏi/đáp án, thay câu template nếu cần. Kiểm tra các tiêu chí chấm và
   chọn kỹ năng cho từng tiêu chí; nội dung ban đầu chỉ là gợi ý từ lời giải.
3. Bấm **Duyệt đề và rubric chấm**. Snapshot đã duyệt giữ nguyên đáp án nguồn,
   đồng thời lưu context chấm được giáo viên xác nhận trong đúng revision.
4. Bấm **Nhập bài làm và chấm**. Trang `/grading` tự nạp đúng đề, revision và học sinh.
   Nhập văn bản từng câu hoặc dùng mục JSON tùy chọn để nhập bài giả lập hàng loạt.
5. Bắt đầu chấm, xem tiến độ/kết quả, tải JSON hoặc dùng **Xem các lần chấm đã lưu**
   để mở lại. Kết quả hoàn tất vẫn đọc được sau khi restart.

`--fake` chỉ giả lập sinh đề; chấm bài không rỗng vẫn cần Ollama với `GRADING_MODEL`.
Chưa tính điểm số, PCM/EAP hoặc ghi cập nhật hồ sơ. Chi tiết API và kiểm thử:
[W08 Exam and Grading Contract](docs/api/W08_Exam_and_Grading_Contract.md).
Phạm vi V1 và những việc còn lại: [W08 Teacher Workflow V1](docs/report/W08_Teacher_Workflow_V1_Handoff.md).

Nếu port 8000 đang được sử dụng, thêm `--port 8001`. Nếu chạy bằng lệnh uvicorn
ở phần dưới, mở `/` và nhập teacher token của server. `--no-browser` yêu cầu đặt
`API_TEACHER_TOKEN` trước. Token launcher được truyền bằng URL fragment, xóa ngay
khi trang đọc xong, không gửi trong URL HTTP hay lưu vào localStorage. Tải lại
trang cần nhập token đã cấu hình hoặc mở lại từ launcher. UI chỉ dành cho giáo
viên test local; chưa có màn hình học sinh.

API mặc định chạy backend thật (`EXAM_BACKEND=qwen`), đọc hồ sơ trực tiếp từ
`data/sample/memory/student_profiles_sample.db` và câu hỏi từ
`data/sample/dataset/question_bank.db`. Hai database M3 chỉ được đọc.

Planner phân loại độc lập theo từng skill: evidence 0 là NO_DATA, 1–2 là PARTIAL;
từ **3 evidence**, mastery dưới **3.0/4** là WEAK. Hai skill yếu nhất nhận 60%
Focus; một skill yếu nhận 40% Focus. Quota độ khó giáo viên đặt là ràng buộc cứng.
Chính sách: [ADR-003](docs/decisions/ADR-003-rule-based-planner-mvp.md).
Pipeline module và duyệt đề: [ADR-004](docs/decisions/ADR-004-modular-generation-and-review.md).

### Chạy backend thật (PowerShell, từ thư mục adaptive-learning)

```powershell
# Cần Python 3.11+ và Ollama đã cài trên máy.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3:4b-q4_K_M
# Nếu Ollama chưa chạy, mở terminal riêng và chạy: ollama serve
$env:API_TEACHER_TOKEN = [guid]::NewGuid().ToString('N')
$env:EXAM_BACKEND = 'qwen'
$env:PROFILE_SOURCE = 'm3'
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:QWEN_MODEL = 'qwen3:4b-q4_K_M'
$env:GRADING_MODEL = 'qwen3:4b-q4_K_M'
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Swagger: `http://127.0.0.1:8000/docs`; Authorize bằng teacher token của process.
Ứng dụng không tự load `.env`; `.env.example` là danh sách biến để cấu hình.

Lấy học sinh thật qua `GET /api/v1/students`. Ví dụ `ST001`, mode `adaptive`:

```json
{
  "student_id": "ST001",
  "generation_mode": "adaptive",
  "selected_topic_ids": ["combinatorics"],
  "total_questions": 4,
  "duration_minutes": 45,
  "difficulty_distribution": {
    "recognition": 20, "understanding": 40,
    "application": 30, "advanced_application": 10
  }
}
```

Gửi body này tới `POST /api/v1/exams/plan` để xem skill ưu tiên, ID câu nguồn,
lý do chọn và cảnh báo thiếu quota. Endpoint này không gọi Qwen, không lưu đề.
Gửi tới `POST /api/v1/exams/generate` để lập kế hoạch, gọi Qwen và nhận đề hoàn chỉnh.
`GET /api/v1/exams/{exam_id}` đọc lại đề kể cả sau khi khởi động lại API.

Qwen chỉ viết lại câu chữ; đáp án lấy nguyên từ M3. Nguồn hiện đều là draft,
cognitive labels dùng mapping ứng dụng ghi trong ADR-002, rubric là tiêu chí tổng
quát cần duyệt. Mọi đề mới giữ `pending_teacher_review`, `auto_status=needs_review`.
Kiểm tra JSON/số liệu chưa chứng minh tương đương ngữ nghĩa hay đáp án nguồn đúng.
Không đổi số liệu bài toán, không sinh template mới hoặc chấm bài/cập nhật mastery.

Lỗi Ollama/model không sẵn sàng trả 503, timeout 504, JSON/số liệu sai sau retry
trả 502. Không lưu đề dở, không âm thầm trả fake. Mỗi process chỉ phục vụ một
request sinh đề Qwen tại một thời điểm; MVP chạy một worker.
Đề lưu riêng tại `data/runtime/exams.db`, không ghi ngược vào nguồn M3.

Để dùng JSON hồ sơ Data theo format đã chốt, đặt `PROFILE_SOURCE=json` và
`API_PROFILE_DIR` tới thư mục chứa `student_profiles.json` có envelope
`fixture_kind/topic_id/students`. Backend Qwen vẫn lấy câu từ SQLite M3.
Mặc định JSON trong repo là demo synthetic, không phải học sinh thật M3.

### Duyệt đề và tạo lại câu hỏi

Các thao tác dưới đây dùng cùng teacher bearer token và trả đề đầy đủ đồng bộ:

- `POST /api/v1/exams/{exam_id}/approve` nhận `expected_revision`,
  `accepted_question_ids` (đủ tất cả ID câu hiện tại) và `notes` tùy chọn.
  Chỉ thao tác này mới chuyển đề sang `approved`; AI không tự duyệt đề.
- `POST /api/v1/exams/{exam_id}/questions/{question_id}/regenerate` nhận
  `expected_revision`. Pipeline Qwen viết lại cùng câu nguồn, giữ đáp án/điểm và
  tạo ID câu mới. Thành công đưa toàn đề về `pending_teacher_review` và bỏ duyệt
  cũ. Fake generator không hỗ trợ thao tác này và trả 409.

Mỗi lần sửa tăng `revision` một đơn vị. Revision cũ trả 409
`EXAM_REVISION_CONFLICT`; client cần tải lại đề. Lỗi model không thay đổi draft.
SQLite giữ các snapshot trong `exam_revisions`, gồm bản đã duyệt trước khi tạo
lại câu. Teacher token dùng chung chưa xác định danh tính từng giáo viên.
Approve hiện chưa giao đề cho học sinh; chưa có student authentication/delivery.

Ví dụ duyệt đề (thay ID bằng các giá trị trong response mới nhất):

```json
{
  "expected_revision": 1,
  "accepted_question_ids": ["QW_example_1", "QW_example_2"],
  "notes": "Đã kiểm tra câu hỏi, đáp án và rubric."
}
```

Pipeline nội bộ: `AllocationPlan → QuestionSelector → ExpressionPlanner →
Qwen generate_one → QuestionValidator → ExamAssembler`. Retry được quản lý
một lần tại `QuestionGenerationService`, dùng chung deadline toàn đề.
Expression hiện giữ nguyên bối cảnh và dạng direct; chưa suy đặc tả toán học từ
văn bản hoặc tự đổi sang indirect.

Policy P3/P2/P1 hỗ trợ cấu hình `SKILL_RELATIONSHIPS_FILE` theo đúng danh mục dữ
liệu. Bộ thử 9 kỹ năng tại `tests/fixtures/nine_skill_relationships.json` không
phải mapping cho 7 kỹ năng M3: không dùng file đó với database M3 hiện tại.
Xem [kế hoạch hai người](docs/design/implementation_plan_two_people.md).

### Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Test tích hợp backend thật dùng HTTP server giả lập Ollama để kiểm tra giao thức,
personalization, failure, provenance và persistence; không thay thế kiểm thử chất
lượng với model thật. CLI thử model độc lập: `python src/ai/qwen_spike.py`.

## Fake FastAPI backend — chế độ tương thích để test/demo

Chạy từ repository root, Python 3.11 trở lên. Các endpoint sinh đề fake không gọi
Ollama/Qwen và không ghi vào Data databases. Phần AI grading riêng được mô tả bên
dưới. Contract sinh đề fake và giới hạn: [N04](docs/notes/N04_architecture_api.md).

### Cài và chạy (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:FAKE_API_TEACHER_TOKEN = [guid]::NewGuid().ToString('N')
$env:EXAM_BACKEND = 'fake'
$env:PROFILE_SOURCE = 'json'
# Chỉ khi UI khác origin; thay bằng origin thực tế của UI:
$env:FAKE_API_CORS_ORIGINS = 'http://localhost:5173'
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Swagger: `http://127.0.0.1:8000/docs`. Dùng nút **Authorize** với bearer token vừa cấu
hình. Tất cả `/api/v1` endpoints đều dành cho teacher; không cấu hình token trả 503,
thiếu token trả 401, token sai trả 403. Đây là access gate cho local fake demo,
không phải hệ thống login/roles cho production. Không nhúng teacher secret vào
student-facing UI hoặc build artifact công khai.

### Gọi API

Trong terminal PowerShell khác, dùng cùng teacher token của process server:

```powershell
$teacherToken = Read-Host 'Teacher token'
$headers = @{ Authorization = "Bearer $teacherToken" }
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/students' -Headers $headers
$body = @{
    student_id = 'DEMO_NEW_001'
    generation_mode = 'default_blueprint'
    selected_topic_ids = @('combinatorics')
    total_questions = 4
    duration_minutes = 45
    difficulty_distribution = @{
        recognition = 20; understanding = 40
        application = 30; advanced_application = 10
    }
} | ConvertTo-Json -Depth 5
$exam = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/exams/generate' `
    -Method Post -Headers $headers -ContentType 'application/json' -Body $body
$exam
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/exams/$($exam.exam_id)" -Headers $headers
```

POST trả complete teacher exam JSON trong cùng request. Dùng
`DEMO_SUFFICIENT_001` và mode `adaptive` để thử cùng HTTP contract.
Profile giữ format Data: `student_id`, `name`, `grade_level`, `skill_mastery`,
`learning_history` với `wrong_questions`. Evidence chỉ có trong từng skill.
API chuyển nguyên hồ sơ cho service; chính sách evidence để lập đề thuộc Planner,
fake chưa áp dụng ngưỡng adaptive hoặc cá nhân hóa theo evidence.

### Test

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Trên Linux/macOS dùng `.venv/bin/python` thay cho `.venv\Scripts\python.exe` và
`export FAKE_API_TEACHER_TOKEN=...` để cấu hình process environment.
Ứng dụng không tự load `.env`.

### Giới hạn / handoff

- N04 ban đầu là file rỗng; contract implementation được ghi lại từ bản draft đã
  review trong cuộc trò chuyện, cùng các compatibility/security decisions rõ ràng.
- Chưa có canonical M3 JSON. [Demo fixtures](data/sample/api_demo/README.md) dùng
  synthetic IDs, không thay thế hoặc aggregate legacy student database.
- Fake ráp câu tĩnh đúng count/distribution; không thực hiện real personalized
  planning hoặc semantic validation. Không có timeout/retry/model-busy machinery
  cho inference vì fake không gọi inference.
- Có 8 câu demo; thiếu source trả 409. Points/scoring trong fixture chưa teacher-review.
- Exam drafts chỉ lưu trong memory của **một worker**, mất khi restart; không có TTL.
- Chưa mở student endpoint hoặc student authentication. `StudentExamResponse` và
  `ExamResponse.student_view()` là allowlist loại answer/solution/rubric/validation
  cho student integration sau này; teacher routes vẫn yêu cầu teacher token.
- Real service thay qua `create_app(generator=...)` hoặc dependency override
  `get_exam_generator`, giữ `ExamGenerator.generate(request, profile) -> ExamResponse`.


## Finalized Exam Generator integration

The existing fake/JSON API and non-adaptive `default_blueprint` requests remain
available. The integrated teacher workflow uses the tracked, project-local Data
Lead databases, with no demo fallback if SQL is unavailable:

```powershell
python -m src.ui
# SQL-backed demonstration without model inference:
python -m src.ui --fake
```

The local launcher binds to loopback, creates an in-memory teacher credential,
and opens the UI. For headless use, configure `API_TEACHER_TOKEN` and use
`--no-browser`. For a plain API deployment, explicitly set `EXAM_BACKEND=qwen`
and `PROFILE_SOURCE=m3`, then run `python -m uvicorn src.api.main:app`.
Environment variables must be exported in the process; `.env` is documentation,
not an automatically loaded credential file.

Adaptive requests omit `difficulty_distribution` (or send null). The Planner
handles all nine skills, including NO_DATA/PARTIAL students. Existing
non-adaptive requests retain their manual distribution. New endpoints are
`POST /api/v1/exams/plan`, `POST /api/v1/exams/{id}/approve`, and
`POST /api/v1/exams/{id}/questions/{question_id}/regenerate`; all require the
existing teacher bearer authentication. Approval and regeneration require
`expected_revision`. Whole-exam approval does not require individual checkboxes.

Adaptive full-exam regeneration uses `POST /api/v1/exams/generate` with optional
`previous_exam_id` and `previous_exam_revision`. The browser sends the displayed
exam's ID/revision; the server loads its sources and prefers different source IDs
within the same skill/difficulty constraints. Reuse remains allowed when capacity
is limited or alternatives fail generation. The previous exam is preserved.

Qwen uses local Ollama (`qwen3:4b-q4_K_M` by default). The launcher enables experimental
Indirect wording; set `KORO_EXPERIMENTAL_INDIRECT=0` for verified-only behavior.
Experimental semantic equivalence remains unproven and visible to the teacher.
Backend answers/solutions stay authoritative. Fake mode demonstrates assembly
without establishing real-model wording quality.

`M3_QUESTION_DB` and `M3_STUDENT_DB` default to the tracked files under
`data/sample/dataset/` and `data/sample/memory/`. They are read-only. Only generated
drafts/revisions are stored in `data/runtime/exams.db` (or `EXAM_DB`), separately
from the canonical databases. Relative database paths resolve from the project
root. Optional skill relationships use `SKILL_RELATIONSHIPS_FILE`; their activation
policy is unchanged from the finalized implementation. No sibling `pre-work`
checkout is required in CI.

See [the integration report](docs/report/finalized_generator_integration.md) for
source provenance, changed files, compatibility decisions and verification.

## AI grading integration (W08, 2026-11-20)

The separate `/grading` page uses the extracted frozen engine
`R2026-11-17-scoped-skill-guidance-v11`, with real local Ollama inference.
It accepts explicitly supplied experimental multi-question context and raw answers.
The synthetic example is reusable from the page or
[`grading-example.json`](src/ui/static/grading-example.json). It has no gold/verdict labels.
Generation remains at `/`; `--fake` affects generation only.

Git Bash, from this repository:

```bash
python -m venv .venv
source .venv/Scripts/activate           # Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
ollama serve                          # separate terminal, only if not already running
ollama list                           # must contain the exact GRADING_MODEL tag
# If missing, explicitly install it yourself: ollama pull qwen3:4b-q4_K_M
export GRADING_MODEL='qwen3:4b-q4_K_M'
python -m src.ui --grading
```

The browser opens with a temporary workspace credential. Click **Nạp ví dụ tổng hợp**,
edit the raw answers if desired, then **Bắt đầu chấm bằng AI**. Reopen using the stored
job ID and download compact result JSON. Press **Ctrl+C** in the server terminal to
stop. For headless/API use, export a secret `API_TEACHER_TOKEN`, then:

```bash
python -m src.ui --grading --no-browser
# Or plain API (single application worker):
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Protected endpoints: `POST /api/v1/grading/jobs` (202),
`GET /api/v1/grading/jobs/{job_id}`, and
`GET /api/v1/grading/jobs/{job_id}/result` (409 until completed).
Each response separates `metadata` from compact `result`. Supply an `idempotency_key`;
identical retries return the same job, changed content with the same key returns 409.
Capacity defaults to four active jobs including the running job. One bounded local
worker processes them; no Redis/Celery. Use **one application process**; a store lease
rejects competing workers on the same machine. Do not share this SQLite worker across hosts.

`COMPLETED` means all questions were processed and persisted; some may be `UNCERTAIN`.
An AI/provider failure never becomes a student error. Explicit blank answers are
`INCORRECT` / `INCOMPLETE_SOLUTION` with `Bài làm tự luận chưa đầy đủ.` and exactly
the question's primary skill in `errors[].skill_ids`. The application applies the
same attribution after a non-blank incomplete verdict passes the frozen engine's
evidence checks. Both cases use `errors[].step = 0` as a missing-work marker;
real assessed `step_results` are preserved without adding a synthetic step.
Internal model `skill_errors` remain evidence-based and unchanged.
The primary comes from the approved question/Template instance's `target_skill_id`;
experimental multi-skill contexts must supply that field explicitly. Legacy
sole-skill contexts use their sole skill; ambiguous multi-skill contexts return
`GRADING_CONTEXT_NOT_READY`. Missing answer records are rejected. There are no
numeric grading scores, overrides or profile updates.

Jobs, original text, exact context and compact results persist in
`data/runtime/grading.db`. At the first grading access after restart, previously
queued/running jobs become `INTERRUPTED`; they are never resumed automatically.
Completed results remain readable. Graceful shutdown also interrupts unfinished work.
Optional `GRADING_DEBUG=true` writes sensitive traces under `data/runtime/grading_debug/`
after the corresponding result transaction. Clean only old diagnostic files with:

```bash
python -m src.grading.cleanup --older-than-days 7
python tools/run_grading_smoke.py --live     # explicit real inference via API + worker
python -m pytest -q --basetemp .pytest_tmp_mira/grading_check
node tests/ui/grading.test.cjs
```

All runtime files are already covered by `.gitignore`. Cleanup never deletes stored
submissions/results. `.env.example` documents separate `GRADING_*` settings; export
them explicitly because the application does not auto-load `.env`.

Approved mode accepts `mode=approved_snapshot`, exact `exam_id`, `exam_revision`,
`student_id` and `answers`; reference data loads server-side from that revision.
New teacher-UI approvals supply explicit `grading_contexts` with reviewed reference
expressions, rubric IDs and per-step skills. These are stored as each question's
`grading_context` in the approved revision; the original marking scheme is preserved.
Older snapshots without those mappings still return `GRADING_CONTEXT_NOT_READY`.
The API never silently fabricates mappings when grading an existing snapshot.
`GET /api/v1/exams/{exam_id}/grading-context?revision=N` prepares answer editors from
the exact approved snapshot. `GET /api/v1/grading/jobs` lists recent stored jobs;
the optional `exam_id` filter selects approved-snapshot jobs for that exam.
The canonical `student_answer_attempt` table exists but is empty; historical
`test_questions` has no original free-text submission. Future database access is
an explicit repository interface, not a completed integration.

The older `src/ai/answer_grading.py` and `scripts/grading/run_demo.py` remain isolated;
their post-extraction semantics differ from this API. Legacy `requires_teacher` and
`teacher_comment` fields remain only for frozen output compatibility, with no teacher
grading workflow. See the [Vietnamese final design](docs/design/W08_AI_Grading_Design_Final.md)
and [precise handoff](docs/report/W08_AI_Grading_Handoff.md) for contracts, database audit,
verification evidence and remaining model limitations.
