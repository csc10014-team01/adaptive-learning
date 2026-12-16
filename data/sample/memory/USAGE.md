# get_student_profiles

## Dữ liệu dùng cho demo và báo cáo

Khi viết test case cho bản demo, lấy mastery và evidence từ bảng
`student_skill_mastery` trong [student_profiles_sample.db](student_profiles_sample.db)
ở cùng commit với bản demo. File có 20 học sinh. ST001–ST015 mỗi em có điểm cho
9 kỹ năng A001–A009 (135 dòng). ST016–ST020 đã có hồ sơ nhưng chưa có dòng điểm kỹ năng.

**Test case ST003.** Chọn ST003 ở chế độ Adaptive. Kết quả mong đợi là chỉ
A002 (quy tắc nhân) được xếp `WEAK`. A002 có mastery 1,8 và vừa đủ 3 bằng chứng.
Mỗi kỹ năng còn lại đều có ít hơn 3 bằng chứng.

| Kỹ năng của ST003 | Mastery | Số bằng chứng trên mỗi kỹ năng |
|---|---:|---:|
| A001 | 3,2 | 1 |
| A002 | 1,8 | 3 |
| A003–A007 | 2,0 | 1 |
| A008 | 3,5 | 2 |
| A009 | 2,0 | 1 |

Có thể kiểm tra lại số liệu trên file SQLite của bản nộp bằng truy vấn sau.

```sql
SELECT skill_id, mastery_score, evidence_count
FROM student_skill_mastery
WHERE student_id = 'ST003'
ORDER BY skill_id;
```

## Kịch bản giả lập dùng để test planner ngày 27/10/2026

Bảng dưới mô tả [profile_scenarios.json](profile_scenarios.json). Bộ giả lập
gồm 20 học sinh, mỗi em có 7 kỹ năng A001–A007. Kết quả mong đợi trong bảng
dùng ngưỡng mastery dưới 3,0 và ít nhất 3 bằng chứng để xếp một kỹ năng là `WEAK`.
[Script seed](seed_sample_profiles.py) yêu cầu danh mục kỹ năng trong JSON khớp
với ngân hàng câu hỏi. Ngân hàng của bản demo có 9 kỹ năng nên script sẽ dừng
trước khi ghi dữ liệu với bộ JSON này.

| Học sinh | Tình huống trong bộ giả lập 27/10 | Kết quả Adaptive của kịch bản |
|---|---|---|
| ST001 | Yếu quy tắc cộng, đủ evidence | Focus một kỹ năng |
| ST002 | Yếu quy tắc nhân, đủ evidence | Focus một kỹ năng |
| ST003 | A001 (cộng) 1,7 với 6 bằng chứng, A002 (nhân) 2,2 với 7 bằng chứng | Focus hai kỹ năng |
| ST004 | Yếu quy tắc nhân và hoán vị | Focus hai kỹ năng |
| ST005 | Yếu quy tắc cộng và hoán vị | Focus hai kỹ năng |
| ST006 | Ba kỹ năng yếu với điểm khác nhau | Chọn hai kỹ năng yếu nhất |
| ST007 | Tất cả đã đạt; mastery ở nhiều mức | Advanced Review |
| ST008 | Tất cả mastery 4.0, nhiều evidence | Advanced Review |
| ST009 | Trộn achieved, partial và no-data | Diagnostic + Maintenance |
| ST010 | Mọi kỹ năng chỉ có 1–2 evidence | Diagnostic Review, không gán WEAK |
| ST011 | Mọi kỹ năng chưa có evidence | Diagnostic Review |
| ST012 | Mastery 2.99 so với 3.00 | Kiểm tra ngưỡng WEAK/ACHIEVED |
| ST013 | Điểm thấp nhưng evidence 2 so với 3 | Chỉ skill đủ evidence được Focus |
| ST014 | Mastery 0 nhưng có 6 evidence | WEAK, không phải NO_DATA |
| ST015 | Mastery 1.49 | Kiểm tra dải độ khó thấp |
| ST016 | Mastery 1.50 và 2.50 | Kiểm tra biên các dải độ khó |
| ST017 | Yếu tổ hợp (A004) | Cảnh báo thiếu nguồn primary phù hợp |
| ST018 | Yếu sơ đồ cây và chỉnh hợp | Cảnh báo thiếu nguồn primary phù hợp |
| ST019 | Trộn achieved và nhiều kỹ năng thiếu dữ liệu | Diagnostic + Maintenance |
| ST020 | Mastery 3.49, 3.50 và các mức cao | Advanced Review, kiểm tra biên 3.50 |

Ở thời điểm lập bộ giả lập, có 53 câu đủ primary annotation (A001=9, A002=42, A003=2). A004–A007 chưa có
câu đủ điều kiện primary. Vì vậy ST017/ST018 vẫn chọn chiến lược focused_practice
nhưng có thể không đạt câu Focus nào và trả `personalized=false` cùng warnings.
Fixture không tự sửa metadata ngân hàng để che thiếu hụt này.

Trong UI, chọn **Cá nhân hóa theo hồ sơ → Xem kế hoạch** để kiểm tra. M3 profiles
được đọc mới mỗi request: chọn lại học sinh để tải điểm mới, không cần restart.
Nếu đang chạy `--fake`, bước tạo đề chỉ ghép câu nguồn; để kiểm tra generation
cá nhân hóa phải chạy backend Qwen. Chọn Standard luôn dùng đề chuẩn dù hồ sơ
đủ evidence. Tổng thể fixture có 13 Focus, 4 Diagnostic và 3 Advanced scenarios.

## 1. Overview

Module này quản lý thông tin hồ sơ học sinh, lịch sử làm bài kiểm tra và mức độ thành thạo các kỹ năng. Dữ liệu được truy xuất từ SQLite database `student_profiles_sample.db`.

Các chức năng chính:
- Xác định trạng thái dữ liệu học tập của học sinh.
- Thêm bài kiểm tra vào lịch sử học tập trong bộ nhớ.
- Truy xuất lịch sử bài kiểm tra và các câu trả lời sai.
- Lấy danh sách toàn bộ học sinh.
- Lấy thông tin chi tiết của một học sinh theo `student_id`.

## 2. Function Descriptions

### 2.1. `update_status(student)`

**Prototype:**
```python
def update_status(student: dict) -> None:
```

**Nhiệm vụ:**

Xác định trạng thái dữ liệu học tập của học sinh dựa trên số bài kiểm tra trong `learning_history`, sau đó cập nhật trường `status` của đối tượng `student`.

**Quy tắc xác định trạng thái:**

| Điều kiện | Status | Ý nghĩa |
|---|---|---|
| Có từ 2 bài kiểm tra trở lên | `sufficent` | Có đủ dữ liệu theo ngưỡng hiện tại |
| Có 1 bài kiểm tra | `partial` | Có dữ liệu nhưng chưa đủ |
| Không có bài kiểm tra | `no_data` | Chưa có dữ liệu học tập |

**Input:**
- `student` (`dict`): hồ sơ học sinh, cần có trường `learning_history` kiểu danh sách.

**Return:** `None`. Hàm cập nhật trực tiếp trường `status` của `student`.

### 2.2. `add_test(test, student)`

**Prototype:**
```python
def add_test(test: dict, student: dict, test_question) -> None:
```

**Nhiệm vụ:**

Thêm thông tin một bài kiểm tra vào lịch sử học tập của học sinh trong bộ nhớ, sau đó cập nhật trạng thái dữ liệu học tập bằng `update_status()`.

**Input:**
- `test` (`dict`): thông tin bài kiểm tra cần thêm.
    test = {
        "test_id": "T001",
        "test_name": "Kiểm tra Đại số tổ hợp",
        "date": "2026-10-21",
        "score": 8.5
    }
- `test_question`: các câu hỏi trong test đó
    test_questions = [
        {
            "question_id": "QA0001",
            "question_order": 1,
            "is_correct": 1
        },
        {
            "question_id": "QA0002",
            "question_order": 2,
            "is_correct": 0
        },
        {
            "question_id": "QA0003",
            "question_order": 3,
            "is_correct": 1
        }
    ]
- `student` (`dict`): hồ sơ học sinh, cần có danh sách lịch sử bài kiểm tra.

**Return:** `None`.

### 2.3. `get_test(student)`

**Prototype:**
```python
def get_test(
    student: dict
) -> list[dict[str, str | list[str]]]:
```

**Nhiệm vụ:**

Truy xuất lịch sử bài kiểm tra của một học sinh từ database, đồng thời lấy danh sách các câu hỏi học sinh trả lời sai trong từng bài.

**Quy trình xử lý:**
1. Lấy các `test_id` từ bảng `Tests` theo `student_id`.
2. Với mỗi bài kiểm tra, truy vấn bảng `test_questions`.
3. Lọc các câu có `is_correct = 0`.
4. Sắp xếp các câu sai theo `question_order`.
5. Trả về danh sách lịch sử bài kiểm tra.

**Input:**
- `student` (`dict`): hồ sơ học sinh, cần có trường `student_id`.

**Return:** `list[dict]`. Mỗi phần tử gồm:
- `test_id` (`str`): mã bài kiểm tra.
- `wrongs` (`list[str]`): danh sách ID câu hỏi trả lời sai.

**Ví dụ:**
```python
[
    {
        "test_id": "T001",
        "wrongs": ["QA0003", "QA0007"]
    },
    {
        "test_id": "T002",
        "wrongs": ["QA0005"]
    }
]
```

Nếu xảy ra lỗi SQLite, hàm in thông báo lỗi và trả về danh sách rỗng `[]`.

### 2.4. `get_all_student()`

**Prototype:**
```python
def get_all_student() -> list[dict[str, object]] | None:
```

**Nhiệm vụ:**

Truy xuất toàn bộ hồ sơ học sinh từ database, bổ sung lịch sử bài kiểm tra và dữ liệu thành thạo kỹ năng, sau đó xác định trạng thái dữ liệu học tập của từng học sinh.

**Quy trình xử lý:**
1. Lấy thông tin cơ bản từ bảng `Students`.
2. Gọi `get_test(student)` để lấy lịch sử bài kiểm tra và các câu trả lời sai.
3. Truy vấn bảng `student_skill_mastery` để lấy dữ liệu thành thạo kỹ năng.
4. Gọi `update_status(student)` để xác định trạng thái dữ liệu học tập.
5. Thêm hồ sơ hoàn chỉnh vào danh sách kết quả.

**Return:** Danh sách các đối tượng `dict`, mỗi đối tượng gồm:

| Trường | Mô tả |
|---|---|
| `student_id` | Mã học sinh |
| `grade_level` | Khối/lớp học |
| `name` | Họ tên |
| `birthday` | Ngày sinh |
| `learning_history` | Lịch sử bài kiểm tra và danh sách câu sai |
| `skill_mastery` | Danh sách kỹ năng, điểm thành thạo và số lượng bằng chứng |
| `status` | Trạng thái dữ liệu học tập |

Hàm trả về danh sách rỗng nếu không có học sinh nào trong database. Trong code hiện tại, kiểu trả về thực tế khi thành công là `list[dict[str, object]]`; chưa có nhánh chủ động trả về `None`.

### 2.5. `get_student_by_id(student_id)`

**Prototype:**
```python
def get_student_by_id(student_id: str) -> dict | None:
```

**Nhiệm vụ:**

Truy xuất hồ sơ chi tiết của một học sinh dựa trên mã `student_id`.

**Quy trình xử lý:**
1. Tìm thông tin học sinh trong bảng `Students`.
2. Nếu không tìm thấy, trả về `None`.
3. Gọi `get_test(student)` để lấy lịch sử bài kiểm tra.
4. Truy vấn `student_skill_mastery` để lấy dữ liệu thành thạo kỹ năng.
5. Gọi `update_status(student)`.
6. Trả về hồ sơ học sinh hoàn chỉnh.

**Input:**
- `student_id` (`str`): mã định danh học sinh cần tìm.

**Return:**
- `dict`: hồ sơ học sinh đầy đủ nếu tìm thấy.
- `None`: nếu không tìm thấy học sinh có mã tương ứng.

## 3. Database Dependencies

Module sử dụng SQLite database có đường dẫn được xác định tương đối với file Python:

```python
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "student_profiles_sample.db"
```

Các bảng được sử dụng:

| Bảng | Vai trò |
|---|---|
| `Students` | Lưu thông tin cơ bản của học sinh |
| `Tests` | Lưu thông tin các bài kiểm tra và học sinh thực hiện |
| `test_questions` | Lưu câu hỏi trong từng bài kiểm tra và kết quả trả lời |
| `student_skill_mastery` | Lưu điểm thành thạo và số lượng bằng chứng theo kỹ năng |

## 4. Example Usage

### Lấy toàn bộ hồ sơ học sinh

```python
students = get_all_student()

for student in students:
    print(student)
```

### Lấy hồ sơ theo mã học sinh

```python
student = get_student_by_id("ST001")

if student is not None:
    print(student)
else:
    print("Student not found")
```

## 5. Notes and Limitations

- `get_test()` truy xuất dữ liệu từ database nhưng không cập nhật database.
- `update_status()` chỉ cập nhật trạng thái trên đối tượng Python, không ghi trạng thái vào database.
- `add_test()` hiện chỉ thêm bài kiểm tra vào danh sách trong bộ nhớ; hàm chưa thực hiện thao tác `INSERT` vào bảng `Tests` hoặc `test_questions`.
- `get_all_student()` và `get_student_by_id()` gọi `update_status()` trước khi trả về hồ sơ.
- Các hàm truy xuất hồ sơ cần database tồn tại và có cấu trúc bảng phù hợp.
- Nên thống nhất tên key `learning_history` trong toàn bộ module để tránh lỗi truy cập dữ liệu.
