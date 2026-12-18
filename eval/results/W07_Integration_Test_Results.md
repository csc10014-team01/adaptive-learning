# W07 Kết quả kiểm thử tích hợp (bản nháp chạy thử)

**Người phụ trách:** Hoài Thương · [Issue #60](https://github.com/csc10014-team01/adaptive-learning/issues/60)
**Ngày chạy:** 20/11/2026, 21/11/2026, 17/12/2026 và 18/12/2026
**Trạng thái:** Bản nháp. Đã chạy phần sinh và duyệt đề ở chế độ giả lập, qua API và qua giao diện (Hoài Thương chạy tay). Từ 21/11, `main` `10476c2` đã có trang và API chấm bài (PR #72); đã chạy thử trang `/grading` với Qwen3 4B thật (mục 2f).

## 1. Cấu hình chạy

| Mục | Giá trị |
|---|---|
| Bản tích hợp | Giao diện và API giả lập chạy trên `main` `bb8bf08` (sau PR #66, 20/11 10:30). `pytest` và phần chấm lõi chạy trên `main` `e6da02b` (sau PR #70, 20/11 20:12, đã gộp vào nhánh `docs/w07-qa-evaluation`). Model mặc định của `main` mới là `qwen3:4b-q4_K_M` (trước là `qwen3:1.7b`) |
| Chế độ sinh đề | **Giả lập** (`backend="fake"`, `profile_source="m3"`), không gọi Qwen |
| Cách chạy | Gọi API qua `TestClient` trong tiến trình, cùng `create_app` mà `python -m src.ui --fake` dùng. Giao diện trình duyệt do Hoài Thương chạy tay, xem mục 2b. |
| Indirect | `KORO_EXPERIMENTAL_INDIRECT=1` (mặc định của launcher) |
| Chế độ chấm bài | `main` `10476c2` (sau PR #72, 21/11 07:46): trang `/grading`, endpoint `POST /api/v1/grading/jobs`, `GET .../jobs/{id}`, `GET .../jobs/{id}/result`. Chạy bằng `python -m src.ui --grading`, `GRADING_MODEL=qwen3:4b-q4_K_M` |
| Môi trường | Python 3.13, FastAPI, môi trường sạch cài từ `requirements.txt` |
| Test của repo | Máy Hoài Thương (Windows, `.venv`, 20/11, `main` `e6da02b`): `603 passed, 1 skipped, 1 warning in 28.06s` (`pytest -q`). Trước đó trên `bb8bf08`: `589 passed, 1 skipped, 1 warning in 52.31s`. Sau khi gộp `main` `10476c2` (21/11): `1 failed, 859 passed, 2 skipped, 1 warning, 14 subtests passed in 110.21s`. Test lỗi: `tests/integration/test_teacher_ui.py::test_ui_config_requires_teacher_access_and_exposes_no_secrets` (`assert 11 == 8`, test đếm số đường dẫn API, chưa cập nhật sau khi thêm 3 endpoint chấm bài). Cảnh báo là `StarletteDeprecationWarning` về `httpx` trong `fastapi.testclient`, không ảnh hưởng kết quả |

Đây là lần chạy trong môi trường thử, chỉ có giá trị tham khảo. Giao diện và pytest đã chạy lại trên máy Hoài Thương. Phần API giả lập qua TestClient vẫn do môi trường thử chạy.

## 2. Kết quả các ca đã chạy

| Ca | Kết quả | Quan sát |
|---|---|---|
| TC-W07-001 | Đạt | Đề default cho ST001 có 4 câu, trạng thái chờ giáo viên duyệt, revision 1 |
| TC-W07-003 | Đạt | ST001 và ST002 nhận đề riêng, `exam_id` khác nhau |
| TC-W07-004 | Đạt | Sinh lại một câu: revision 1 → 2, chỉ một câu bị thay, các câu khác giữ nguyên. **Câu sinh lại đổi sang ID mới** (`FQ_…` → `QT_…`) |
| TC-W07-005 | Đạt | Sinh lại 3 lần liên tiếp: revision 1, 2, 3, 4 |
| TC-W07-006 | Đạt | Duyệt revision 4 → trạng thái đã duyệt, revision 5. Nội dung đọc lại khớp bản đã duyệt |
| TC-W07-007 | Đạt | Duyệt bằng revision cũ → 409 `EXAM_REVISION_CONFLICT`. Đề không đổi trạng thái |
| TC-W07-010 | Đạt | Đề default (4 câu) và adaptive (6 câu) đều có câu hỏi, đáp án, lời giải, barem |
| TC-W07-037 | Một phần | Báo cáo chất lượng có trong phản hồi giáo viên (NEEDS_REVIEW, C1–C4). Chưa kiểm tra bản học sinh và giao diện |
| TC-W07-038 | Đạt | Đề default: tối đa C1/C2/C3 = 45/35/20, C4 không áp dụng. Gửi điểm C4 → 422 |
| TC-W07-039 | Đạt | Đề adaptive: tối đa 35/25/20/20. Chỉ gửi C1, C2 → tổng để trống, báo cáo vẫn NEEDS_REVIEW |
| TC-W07-040 | Đạt | Duyệt đề NEEDS_REVIEW được; báo cáo vẫn NEEDS_REVIEW, tổng để trống |
| TC-W07-041 | Đạt | Gửi đủ C1–C4 (30/20/15/15): tổng 80, báo cáo PASS, đề đã duyệt. Đọc lại vẫn giữ kết quả |
| TC-W07-042 | Đạt | Fingerprint sai, điểm vượt mức, tiêu chí trùng đều bị từ chối (422). Đề không được duyệt, không lưu đánh giá |
| TC-W07-044 | Đạt | Sinh lại sau khi có đánh giá: điểm thủ công cũ bị xóa, báo cáo mới gắn revision mới |
| TC-W07-045 | Đạt | 20 học sinh, đề adaptive 6 câu: số câu thực tế khớp kế hoạch mức độ khó ở cả 20 đề (lệch 0%) |

## 2b. Kết quả chạy tay trên giao diện (`python -m src.ui --fake`, 20/11)

Đề `FE_a17ffe576dd543fd9e638e7299f94850`, ST009, 5 câu, 30 phút.

| Ca | Kết quả | Quan sát |
|---|---|---|
| TC-W07-001, 010 | Đạt | Sinh đề, chờ duyệt, 5/5 câu đủ câu hỏi, đáp án, lời giải, barem |
| TC-W07-002 | Chưa chấm | Đáp án 5/5 câu đúng, câu 3 sinh lại n=7, 3, 12 đều đúng. Chưa chấm 0-4 |
| TC-W07-004, 005 | Đạt | Mỗi lần sinh lại chỉ đổi câu 3, phiên bản tăng 1. Log server có 6 yêu cầu regenerate cho đề này, 1 + 6 + 1 lần duyệt = phiên bản 8, bộ đếm đúng. Một lần sinh lại cho ra lại đúng n=8 |
| TC-W07-007 | Đạt | Tab cũ (phiên bản 6) báo "Phiên bản đã cũ", khóa nút duyệt khi tab khác đã sinh lại (7). Đề vẫn chờ duyệt. Log server có `POST …/approve 409 Conflict` ở tab cũ, rồi `approve 200 OK` ở bản mới nhất |
| TC-W07-006, 040 | Đạt | Duyệt ở phiên bản 7 → "Giáo viên đã duyệt đề", phiên bản 8, báo cáo vẫn "Cần giáo viên đánh giá", không tổng điểm. Chưa đối chiếu lại từng câu sau duyệt |
| TC-W07-037 | Một phần | Báo cáo hiển thị đủ C1-C4 ở giao diện giáo viên. Bản học sinh chưa kiểm tra |
| TC-W07-047 | Một phần | Lời giải hiện ký hiệu thô `A_5^3`, `n^2` |

Phát hiện thêm từ giao diện:
- Lưu ý hệ thống trong báo cáo chất lượng viết bằng tiếng Anh. Cảnh báo "Legacy bank prose has no supported mathematical specification" lặp 4 lần, không nêu câu nào. Danh sách kỹ năng hiện dạng thô, lỗi "1 tests".
- Mở đề bằng "Mở đề đã lưu" không đồng bộ ô học sinh và hồ sơ bên trái: đề ST009 nhưng hồ sơ hiện ST001.
- Giao diện chưa có chỗ nhập điểm C1-C4, các ca chấm chất lượng (039, 041, 042, 044) chỉ làm được qua API.
- Lời giải câu 3 luôn có câu thừa "Với n = 0, quy ước 0! = 1". Barem câu từ ngân hàng chỉ 1 bước.
- "Tạo lại câu này" có thể cho ra đúng câu cũ (n=8 hai lần liên tiếp) nhưng phiên bản vẫn tăng. Giáo viên có thể tưởng câu đã đổi.
- Token giao diện chỉ nằm trong bộ nhớ tab. Tải lại trang là mất kết nối, tab mới phải nhập token.

## 2c. Đối chiếu EA0004 và lỗi sinh từ 30 đề Qwen thật có sẵn (nhóm chạy 14/11)

Đây là kết quả của nhóm, chạy ngày 14/11 với `qwen3:1.7b` qua Ollama 0.40.16 (Q4_K_M), không phải lần chạy mới của Hoài Thương. Hoài Thương chỉ đối chiếu kết quả. Chấm người của bộ này vẫn ở trạng thái PENDING, đánh giá chính thức làm ở W09.

| Chỉ số | Giá trị |
|---|---|
| Số ca | 30 (15 cặp strict và experimental), 30/30 ra đề hoàn chỉnh |
| Gọi Qwen | 102 lần: 73 đạt, 11 cần xem lại, 18 bị loại, 0 lỗi kết nối |
| Thời gian | Khoảng 357 giây cho 30 đề (khoảng 12 giây mỗi đề) |
| Đề có EA0004 | 24/30 (12 strict, 12 experimental) |
| EA0004 trong đề cuối | 24/24 là câu Direct, đáp án đúng (n=9 → 72, n=3 → 6), strict và experimental giống hệt nhau |
| EA0004 Indirect | Chỉ thử ở 3/12 đề experimental (C04, C14, C24), mỗi đề 2 lần. Cả 6 lần bị loại: 4 lần sao chép câu Direct, 2 lần đổi hoặc thiếu số liệu. Sau đó quay về Direct |
| EA0004 đổi nghĩa lọt vào đề cuối | Không có |

Ý nghĩa cho TC-W07-012, 013:
- Với EA0004, bật hay tắt Indirect không làm đề cuối khác nhau. Bật Indirect chỉ thêm các lần gọi Qwen bị loại. Có thể báo Nghi chọn cấu hình strict cho demo nếu cần ổn định.
- Hệ thống chỉ kiểm số liệu và cấu trúc, không kiểm tương đương ngữ nghĩa. Cảnh báo này nằm sẵn trong báo cáo ("semantic and cognitive equivalence are NOT verified"), nên một câu Indirect đổi nghĩa mà giữ số liệu vẫn có thể lọt qua. Ca EA0004 bị loại ở lần này là nhờ kiểm số liệu và kiểm sao chép.
- Các mẫu khác bị loại nhiều hơn: EA0013 4/10, EA0012 3/15, EA0018 3/15, EA0017 2/20 (đều ở Indirect).

## 2d. Phần chấm bài lõi (chưa qua API), `main` `e6da02b`

`main` đã có `src/ai/answer_grading.py` (bộ ánh xạ sau khi AI tách bước), nhưng chưa có API nộp bài hoặc chấm bài. Hoài Thương chạy `scripts/grading/run_demo.py` (không gọi Qwen, dữ liệu giả lập, `allow_demo=True`):

| Câu | Kết quả tổng thể | Khớp nhãn tham chiếu |
|---|---|---|
| QA0007 | CORRECT | Có |
| QA0038 | CORRECT | Có |
| QA0064 | INCORRECT | Có |
| QA0102 | UNCERTAIN, `REFERENCE_UNVERIFIED` | Có |

Tương ứng TC-W07-022, 023, 024, 026: **Một phần**, vì chỉ kiểm nhãn tổng thể, chưa kiểm các trường chi tiết (từng bước, nhận xét, mức, `requires_teacher`) và chưa qua API. Thời gian ánh xạ khoảng 0,0001 đến 0,0002 giây, không gồm thời gian Qwen tách bước. Tài liệu nhóm ghi QA0102 có đáp án DB 156 không khớp đề và lời giải (lỗi dữ liệu nguồn).

## 2e. Chạy Qwen thật trên máy Hoài Thương (Qwen3 4B)

### Indirect bật (TC-W07-011, 012)

Cấu hình: Ollama 0.40.16, `qwen3:4b-q4_K_M` (mặc định mới của `main` `e6da02b`), `python -m src.ui` không `--fake`, `KORO_EXPERIMENTAL_INDIRECT` mặc định (bật). Máy Windows chạy CPU.

| Mục | Kết quả |
|---|---|
| Thời gian sinh đề adaptive 4 câu | Khoảng 40 giây (đề đầu, có thể gồm thời gian nạp model). Cần đo thêm các đề sau |
| Câu EA0004 gặp | 3 lần (câu 2, sinh lại hai lần) |

| Lần | Tham số | Cách trình bày | Đánh giá |
|---|---|---|---|
| 1 | n = 11 | Indirect | Mơ hồ: "cần chụp bao nhiêu bức ảnh khác nhau để đảm bảo…" có nguy cơ hiểu thành số lượng tối thiểu. Đáp án 110 đúng |
| 2 | n = 5 | Direct | Đúng, giống câu gốc. Indirect không được dùng, hệ thống quay về Direct |
| 3 | n = 8 | Indirect | **Đổi nghĩa.** Đề hỏi số lần đi chơi tối đa trước khi chọn lại cặp đã đi chơi, thay cho "chọn một người từ A và một người từ B không phải cặp đôi đã cho". Đáp án trong đề là 56 và lời giải nói "n cặp bị loại vì là các cặp đôi đã cho", không khớp với lời văn của đề |

Bổ sung (Indirect vẫn bật): sinh lại thêm 3 lần ra n = 10, 7, 11 đều Direct và đúng nghĩa. Tổng 6 câu EA0004 với Indirect bật: 2 câu Indirect (1 mơ hồ, 1 đổi nghĩa), 4 câu Direct đúng.

Kết luận cho TC-W07-012: **Không đạt** với Indirect bật. Lỗi "đổi nghĩa làm đáp án không còn khớp đề" từng ghi nhận vẫn xảy ra với Qwen3 4B. Hệ thống chỉ hiện cảnh báo chung "chưa kiểm chứng đầy đủ về ngữ nghĩa toán học" và không chặn câu. Mẫu nhỏ (3 câu), chưa đủ để nêu tỷ lệ lỗi. So sánh với Indirect tắt ở bên dưới (TC-W07-013).

### Indirect tắt (TC-W07-013)

Cấu hình: như trên, thêm `KORO_EXPERIMENTAL_INDIRECT=0` (khởi động lại server lúc 23:26). Học sinh ST010, đề adaptive 4 câu. **Sinh đề: 22 giây.**

| Lần | Tham số | Cách trình bày | Đáp án | Đánh giá |
|---|---|---|---|---|
| 1 | n = 8 | Direct | 56 | Đúng, giống câu gốc |
| 2 | n = 7 | Direct | 42 | Đúng |
| 3 | n = 12 | Direct | 132 | Đúng |
| 4 | n = 11 | Direct | 110 | Đúng |
| 5 | n = 5 | Direct | 20 | Đúng |

Cả 5 lần chỉ dùng câu Direct đã xác minh, không hiện cảnh báo Indirect. Lời giải khớp đề (N = n² − n).

So sánh:

| Cấu hình | Số câu EA0004 | Câu Indirect | Câu có vấn đề |
|---|---|---|---|
| Indirect bật | 6 | 2 | 2 (1 mơ hồ, 1 đổi nghĩa) |
| Indirect tắt | 5 | 0 | 0 |

Kết luận cho TC-W07-013: **Đạt**. Tắt Indirect tránh được lỗi đổi nghĩa ở mẫu này. Mẫu nhỏ, chưa đủ để nêu tỷ lệ. Đề nghị nhóm (Nghi, Trân) dùng `KORO_EXPERIMENTAL_INDIRECT=0` cho demo, hoặc bổ sung kiểm tra ngữ nghĩa trước khi cho Indirect hiện ra. Thời gian sinh đề: 22 giây (đề đầu sau khi khởi động lại, ST010) so với khoảng 40 giây ở lần đầu có thể gồm nạp model. Hai số đo khác điều kiện nên chưa so sánh trực tiếp.

## 2f. Chấm bài thật trên trang `/grading` (21/11, `main` `10476c2`)

Cấu hình: Qwen3 4B (`qwen3:4b-q4_K_M`) qua Ollama, máy Windows CPU, dữ liệu thử nghiệm tổng hợp (không phải đề đã duyệt). Câu `SYN_SUM` (2 bút đỏ + 3 bút xanh, đáp án 5) và `SYN_PRODUCT` (3 áo × 2 quần, đáp án 6).

| Ca | Bài làm | Kết quả | Thời gian | Đánh giá |
|---|---|---|---|---|
| Mẫu tổng hợp (job `G_feab5ebf…`) | SYN_SUM 2 + 3 = 5; SYN_PRODUCT 3 × 2 = 7 | CORRECT; INCORRECT, lỗi A008 ("Sai phép tính: 3 * 2 = 7; giá trị đúng là 6") | 60,4 giây; 40,4 giây (lần đầu, gồm nạp model) | Đúng nhãn mong đợi cả hai |
| TC-W07-030 bỏ trống (job `G_7f77b128…`) | SYN_SUM để trống | INCORRECT, "Bài làm tự luận chưa đầy đủ.", không kỹ năng lỗi | 0,0 giây | Đạt, không gọi model |
| TC-W07-031 cách giải khác (job `G_9dee676f…`) | SYN_SUM "đếm từng bút: 1, 2, 3, 4, 5" | CORRECT | 31,4 giây | Đạt |
| TC-W07-026 bài mơ hồ (job `G_842562573…`) | SYN_PRODUCT "nhiều cách ghép lắm thầy ơi" | INCORRECT, "chưa trình bày cách đếm cụ thể", tổng kết "0 câu cần xem lại" | 26,6 giây | Chưa tái hiện UNCERTAIN |
| TC-W07-034 mở lại job | Mở `G_842562573…` sau khi tải lại trang | 2/2 câu, SYN_SUM CORRECT 32,5 giây, tổng 59,1 giây, giống lần chấm đầu | không đổi | Đạt |

Nhận xét:
- Sau khi model đã nạp, mỗi câu mất khoảng 26 đến 33 giây.
- Bài mơ hồ được chấm INCORRECT và hệ thống không chuyển giáo viên. Cần nhóm xác nhận đây là chủ đích, vì README nói chỉ dừng ở lỗi đầu tiên mỗi câu và không có điểm số.
- Mẫu rất nhỏ (5 câu chấm), chưa đủ để nêu độ chính xác.
- Chưa tạo được ca UNCERTAIN (chuyển giáo viên). Chưa xác nhận việc đọc lại kết quả sau khi dừng và chạy lại server (TC-W07-033). Chưa thử gửi lại cùng `idempotency_key` (TC-W07-032) và các ca gọi API không có token.

## 2g. Chạy bổ sung ngày 17/12 (sau khi nộp báo cáo) trên trang `/grading`

Cấu hình: `main` `94aa14c`, `python -m src.ui --fake --grading`, sinh đề giả lập (không gọi AI sinh đề), chấm bằng Qwen3 4B (`qwen3:4b-q4_K_M`) qua Ollama 0.40.22. Máy Windows chỉ chạy CPU (log Ollama: `id=cpu`, `total_vram=0 B`, RAM trống khoảng 5 GB). Đề `FE_bc315082…` revision 2 của ST001 (QA0005, QA0052, EA0017 n=5, QA0101), đã duyệt. Đây là dữ liệu thay thế cho bài mẫu TA0001: bốn mã `QA0007`, `QA0038`, `QA0064`, `QA0102` không có trong đề sinh ra (mục 4, phát hiện 1), nên TC-W07-025, 027, 032 không chạy được trên đúng dữ liệu mẫu.

| Job | Bài làm | Kết quả | Thời gian |
|---|---|---|---|
| `G_494e4604…` (12:49 UTC) | `31 + 22 = 53 cách`; `43200`; `5! = 120`; `C(20,2) = 190` | Q1, Q3, Q4 CORRECT, mức 4/4; Q2 UNCERTAIN, chuyển giáo viên (đáp án 43200 đúng nhưng AI không đủ căn cứ kết luận) | 379,9 giây (Q1 96,6; Q2 109,1; Q3 78,3; Q4 95,8) |
| `G_77493341…` (13:01 UTC, lượt làm mới, cùng bài) | giống job trên | giống hệt job trên, kể cả Q2 UNCERTAIN | 305,5 giây (Q1 66,3; Q2 67,8; Q3 83,5; Q4 87,9) |
| `G_2cce9306…` (Ollama tắt) | Q1 `31 + 22 = 53 cách chọn`, ba câu còn lại như trên | cả 4 câu NEEDS_REVIEW, UNCERTAIN, rubric SKIPPED (`verdict_unresolved`) | 8,2 giây |
| `G_54608d92…` (bài sai) | Q1 `31 × 22 = 682`; Q2 để trống; Q3 `5! = 25`; Q4 `20 × 19 = 380` | Q1 INCORRECT (A001), mức 2; Q2 INCORRECT (`INCOMPLETE_SOLUTION`), mức 0, không gọi model; Q3 INCORRECT (A008, "5! = 25; giá trị đúng là 120"), mức 3; Q4 UNCERTAIN, chuyển giáo viên | 782,8 giây (Q1 134,7; Q2 0,0; Q3 554,9; Q4 93,1) |

Kết quả theo ca:

| Ca | Kết quả | Căn cứ |
|---|---|---|
| TC-W07-002 | Đạt | 1 đề giả lập, 4 câu đúng; C1.1 3,75, C1.2 4,00, C1.3 3,25 (thang 0-4), không lỗi nặng. Một người chấm, có trợ lý AI hỗ trợ đề xuất mức |
| TC-W07-046 | Đạt | 4 đề sinh lại; C3.2 = 3/4, không lặp câu trong đề; độ đa dạng thấp (đề 4 giống đề 2, hai bộ câu xen kẽ) |
| TC-W07-025 | Đạt, kèm hạn chế | Mức trong miền 0-4, mức 0 hợp lệ, có nhận xét và `AI_GRADED`. Mức 2 và 3 ở hai câu sai không nhất quán với phán quyết |
| TC-W07-027 | Đạt (dữ liệu thay thế) | 3 câu giữ nguyên khi mở lại, câu chờ giáo viên vẫn chờ |
| TC-W07-029 | Đạt | Tắt Ollama: chuyển giáo viên, không có kết quả giả, không mất câu |
| TC-W07-032 | Đạt (dữ liệu thay thế) | Chấm lại cùng nội dung không tạo bản ghi mới; lượt làm mới tạo job mới; danh sách có đúng hai dòng |

Nhận xét:
- Không có bài sai nào bị phán CORRECT: Q1 và Q3 INCORRECT với lỗi cụ thể, Q4 UNCERTAIN (kết quả 380 gấp đôi đáp án 190) và được chuyển giáo viên.
- Mức rubric 0-4 do Qwen3 4B tạo ra không nhất quán với phán quyết: hai câu INCORRECT vẫn được mức 2 và 3 trong khi rubric W06 coi sai toán học là lỗi nặng. Nhận xét câu 1 còn tự mâu thuẫn ("kết quả cuối cùng đúng (682)" trước khi nêu đáp án đúng là 53). Giao diện ghi mức này không phải điểm thành phần. Nên xem mức là gợi ý cho giáo viên.
- Câu 2 (đáp án đúng 43200) cả hai lần đều UNCERTAIN: hệ thống chọn chuyển giáo viên thay vì kết luận sai. Câu trống được xử lý bằng luật có sẵn, `inference_calls` = 0, dù nhãn là `AI_GRADED`.
- Thời gian trên CPU: 305,5 đến 379,9 giây với bài đúng, 782,8 giây với bài sai. Riêng phần rubric của Q3 bài sai mất 514,6 giây chỉ với một lần gọi model.
- Mẫu nhỏ (4 lượt, một đề), chỉ dùng để kiểm hành vi, không đủ để nêu độ chính xác.
- Chưa chạy: TC-W07-008, 028, 043 (cần gây lỗi sinh đề), TC-W07-014 (cần kết quả Qwen sinh đề thật), TC-W07-036 (chưa chạy liền mạch và không có QA0102 trong đề).

## 2h. Chạy bổ sung ngày 18/12 (TC-W07-028 và TC-W07-043)

Cấu hình: `main` `79577a6`, `python -m src.ui --fake` (TC-043) và `python -m src.ui --fake --grading` với `OLLAMA_BASE_URL=http://127.0.0.1:11435` trỏ tới dịch vụ Ollama giả `mock_ollama.py` (TC-028), sinh đề giả lập. Đề chấm: `FE_acc1cf84…` rev 2 của ST001 (QA0008, QA0056, EA0017, QA0101); bài làm 31; 15120; 6! = 720; C(20,2) = 190.

| Ca | Gây lỗi | Kết quả |
|---|---|---|
| TC-W07-028, JSON hỏng | Dịch vụ giả trả chuỗi không phải JSON | Cả 4 câu NEEDS_REVIEW, UNCERTAIN, `requires_teacher` = true, không có `step_results` hay `errors`; rubric SKIPPED (`verdict_unresolved`); 8 lần gọi (2 lần mỗi câu) rồi dừng; 0,4 giây |
| TC-W07-028, mức ngoài miền | Dịch vụ giả trả `observed_level` = 9 | Cả 4 câu vẫn AI_GRADED, CORRECT; rubric SKIPPED (`rubric_invalid_output`), `observed_level` = null, 2 lần gọi và 1 lần thử sửa mỗi câu; không chuyển giáo viên; 0,5 giây |
| TC-W07-043 | Sửa đáp án câu 1 trong cơ sở dữ liệu trước khi duyệt | Duyệt bị từ chối: `EXAM_QUALITY_QUALITY_FAIL`, "W06 quality gate: QUALITY_FAIL"; nút duyệt không bị khóa sẵn |

Kết quả theo ca:

| Ca | Kết quả | Căn cứ |
|---|---|---|
| TC-W07-028 | Một phần | Đầu ra lỗi không bị lưu thành kết quả hợp lệ và có giới hạn thử lại. JSON hỏng thì chuyển giáo viên có lý do. Mức rubric ngoài miền thì bị bỏ nhưng câu không chuyển giáo viên, giáo viên không được báo. Chưa thử rubric chọn mã sai |
| TC-W07-043 | Một phần | Quality Gate chặn đúng khi duyệt (409 `EXAM_QUALITY_QUALITY_FAIL`) nhưng giao diện không khóa nút duyệt sẵn. Đề lỗi tạo bằng sửa dữ liệu, chưa thử quota cứng |

Nhận xét:
- Với lỗi rubric, nên cân nhắc gắn cờ cho giáo viên hoặc ghi cảnh báo, vì hiện tại chỉ có `reason_code` trong kết quả.
- Nút duyệt chỉ khóa theo `quality_report.approval_blocked` tính lúc sinh đề; đề bị sửa sau đó chỉ bị chặn ở bước gọi API.
- Dịch vụ AI giả không thay cho Qwen thật; mẫu nhỏ (một đề, một lượt mỗi chế độ).
- Chưa chạy: TC-W07-008 (không gây được lỗi sinh đề: khi Ollama không truy cập được, hệ thống vẫn trả đề đầy đủ từ ngân hàng câu hỏi), TC-W07-014, TC-W07-036.

## 3. Ca chưa chạy và lý do

| Ca | Lý do |
|---|---|
| TC-W07-002 | Đã chạy bổ sung 17/12 trên một đề giả lập (mục 2g). Bộ sinh giả lập dùng câu có sẵn trong ngân hàng nên không thay cho kết quả Qwen thật |
| TC-W07-008 | Chưa gây được lỗi sinh đề: khi Ollama không truy cập được, hệ thống vẫn trả đề đầy đủ từ ngân hàng câu hỏi. TC-W07-043 đã chạy 18/12 (mục 2h). TC-W07-009 chỉ có bằng chứng gián tiếp từ log 14/11 (mục 2c) |
| TC-W07-011 | Đã chạy một phần với Qwen3 4B (mục 2e), chưa đối chiếu hết các câu còn lại |
| TC-W07-014 | Chờ có kết quả Qwen thật để tách hai bảng |
| TC-W07-046 | Đã chạy bổ sung 17/12 trên 4 đề giả lập (mục 2g). Báo cáo tự động vẫn chỉ ghi "cần giáo viên đánh giá" cho C3, chưa có cảnh báo trùng lặp |
| TC-W07-047 | Cần mở giao diện trình duyệt để xem công thức |
| TC-W07-015 đến 021 | Chưa ghi kết quả trong bản này (TC-W07-028 đã chạy 18/12, mục 2h). API chấm bài đã có từ `main` `10476c2`. TC-W07-025, 027, 029, 032 đã chạy ngày 17/12 (mục 2g); TC-W07-025 áp dụng lại được vì kết quả nay có `observed_level` |

## 4. Phát hiện cần báo nhóm

1. **Mã câu của bài nộp mẫu không trùng mã câu của đề sinh ra.** Bài mẫu dùng `QA0007`, `QA0038`, `QA0064`, `QA0102`, trong khi đề sinh ra dùng `question_id` dạng `FQ_…` (mã `QAxxxx` nằm ở `source_ref.id`). Trong 20 học sinh x 2 chế độ x đề 10 câu, bốn mã này không xuất hiện trong đề nào. Cả bốn có trong ngân hàng câu hỏi, nên cần dựng đề demo có đúng các câu này, hoặc quy định cách gắn bài mẫu với đề đã duyệt. Việc này ảnh hưởng GRD-01 và kịch bản demo bước 3. Người nên xử lý: Khánh Như và Ánh Dương.
2. **Sinh lại câu đổi ID câu.** Câu sinh lại nhận `question_id` mới. Bài nộp phải gắn theo đề đã duyệt cuối cùng, không dùng ID cũ.
3. **Sinh lại sau khi đã duyệt trả đề về trạng thái chờ duyệt** (revision tăng, đánh giá thủ công bị xóa, API trả 200). Có thể là chủ đích, nhưng giáo viên có thể mất bản đã duyệt mà không bị cảnh báo. Cần nhóm xác nhận.
4. **Gửi `quality_review` có tiêu chí trùng** trả mã `REQUEST_VALIDATION_ERROR`, khác mã `INVALID_QUALITY_REVIEW` của hai lỗi còn lại. Cả ba đều 422.
5. **Điểm PASS chỉ dựa vào phần bằng chứng giáo viên gửi.** Gửi điểm 30/20/15/15 kèm bằng chứng ngắn vẫn được PASS với tổng 80. Quality Gate cũng ghi hệ thống tin người dùng đã xác thực.

## 5. Lỗi chặn demo

- Một test trên `main` đang đỏ: `test_teacher_ui.py` kiểm tra API công khai có đúng 8 đường dẫn, nay là 11 sau khi thêm chấm bài. Cần nhóm W08 cập nhật test.
- Trang chấm bài nhận ngữ cảnh câu hỏi và bài làm gửi trực tiếp, không đọc đề đã duyệt trong DB. Chưa kiểm tra liên kết giữa đề đã duyệt ở trang sinh đề và bài nộp ở trang chấm bài.
- Chưa tái hiện ca UNCERTAIN (chuyển giáo viên), nên chưa kiểm được luồng chấm tay.
- Chưa có kiểm tra ngữ nghĩa cho Indirect (mục 2e). Đề xuất tắt Indirect khi demo.

## 6. Việc chuyển W08

[Người phụ trách và mốc cho chấm tay, chốt toàn bài và cập nhật hồ sơ PCM/EAP: chờ Nghi xác nhận]
