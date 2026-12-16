# Rubric mức đạt bài làm học sinh

Phiên bản: `student-answer-v1`. Ngày: 16/12/2026.

Rubric dùng cho một câu tự luận. Nó cung cấp observation cho PCM, không phải
rubric C1–C4 đánh giá chất lượng đề, điểm thành phần, hay mastery của kỹ năng.
Định nghĩa thực thi nằm ở `src/grading/rubric.py`; bước cấp mức ở
`src/grading/rubric_assessment.py`. Đây là phiên bản của dự án, chưa có kết quả
evaluation với giáo viên xác nhận khả năng AI áp dụng đúng các mức.

| Mức | Tiêu chí |
|---|---|
| 0 | Bỏ trống hoặc chưa thể hiện phần làm đúng liên quan đến yêu cầu. |
| 1 | Có nhận diện hoặc thiết lập liên quan, chưa hình thành cách giải phù hợp. |
| 2 | Có cách giải phù hợp nhưng còn lỗi hoặc thiếu sót quan trọng. |
| 3 | Lập luận chính hợp lệ, gần hoàn chỉnh; còn lỗi cục bộ hoặc thiếu sót nhỏ. |
| 4 | Lời giải đúng và đủ căn cứ; chấp nhận phương pháp khác và trình bày ngắn gọn. |

## Cách áp dụng

Đọc toàn bộ bài làm theo yêu cầu thực tế của câu và tiêu chí toán học riêng.
Không đếm số dòng, số bước đúng trước lỗi đầu tiên hoặc số bước giống lời giải mẫu.
Đáp số đúng không bù cho lập luận sai. Lời giải ngắn nhưng đủ căn cứ có thể đạt 4.
Một sai sót số học cục bộ sau lập luận đúng có thể đạt 3; vi phạm điều kiện đếm
cốt lõi không thành lỗi nhỏ chỉ vì nó nằm ở một dòng.

Ví dụ câu: “Chọn 3 học sinh từ 8 học sinh, không xét thứ tự. Giải thích số cách.”

| Mức | Bài làm minh họa và căn cứ |
|---|---|
| 0 | Bỏ trống hoặc “Em không biết làm”: không có phần làm đúng liên quan. |
| 1 | “Cần chọn 3 học sinh từ 8 học sinh”, chưa có mô hình/cách tính: mới nhận diện dữ kiện. |
| 2 | Chia 8 học sinh thành hai nhóm 4; chỉ tính C(4,1)×C(4,2) rồi kết luận đã đủ: có cách đếm phù hợp cho một trường hợp, bỏ sót các trường hợp quan trọng. |
| 3 | Giải thích không xét thứ tự, viết C(8,3)=8×7×6/(3×2×1), nhưng tính kết quả 54: lập luận chính đúng, sai số học cục bộ. |
| 4 | Giải thích chọn tổ hợp và tính C(8,3)=56. Hoặc chia hai nhóm 4, xét đủ bốn trường hợp và cộng 4+24+24+4=56. |

Chỉ ghi “56” không chứng minh được cách giải khi câu yêu cầu giải thích. Chọn mức
theo phần thực sự được thể hiện; không tự cho mức 4 vì đáp số khớp. Dùng các bài
development riêng để rà soát ranh giới trước khi khóa bộ evaluation.

## Kết quả chưa đủ căn cứ

`observed_level=null` không phải mức 0. Hệ thống không tạo observation khi verdict
chưa kết luận, bước cấp mức hết thời gian, evidence không thuộc bài làm, mức ngoài
0–4 hoặc hai đầu ra mâu thuẫn. CORRECT đi cùng mức 4; INCORRECT có thể đi cùng
mức 0–3. Khi mâu thuẫn, một repair hữu hạn được phép đánh giá lại; nếu chưa giải
quyết được thì bỏ khỏi lần cập nhật, giữ lý do, không tự ép mức để khớp verdict.

Bài trắng được cấp mức 0 không cần model khi context được hỗ trợ. Context có
reference dạng nhiều phần/ký hiệu ngoài tập của engine được đánh dấu unsupported:
giữ nguyên dữ liệu, công bố chưa kết luận và không cập nhật từ câu đó. Đây là giới
hạn hệ thống, không phải lỗi của học sinh.

## Lưu trữ và sử dụng

- Mỗi câu tạo tối đa một observation cho kỹ năng chính đã gắn trong revision.
- Giáo viên tùy chọn kiểm tra/chỉnh reference và tiêu chí trước khi duyệt đề.
- Sau lượt chấm, hệ thống tự chốt các câu hợp lệ và tính PCM tích lũy. Không chờ
  giáo viên xác nhận mức và không bổ sung muộn các câu bị loại trong cùng lượt.
- Gửi lại/chấm lại cùng attempt trả kết quả đã lưu. Học sinh thực sự làm lượt mới
  dùng attempt ID mới, kể cả khi đáp án giống nhau.
- Thay rubric/registry cần phiên bản mới và quyết định chuyển dữ liệu rõ ràng;
  không âm thầm trộn các thang hoặc tham số không tương thích.

## Evaluation cần thực hiện

AG03: số mức khớp reference / mọi bài có reference level đã thử; null/timeout tính
không khớp. AG04: số bài cấp mức hợp lệ, đủ điều kiện PCM / cùng mẫu số đó. Chốt
nhãn trước inference và không đưa gold vào prompt. Các test transport giả lập
chứng minh luồng/validation, không đo được hai metric chất lượng này.
