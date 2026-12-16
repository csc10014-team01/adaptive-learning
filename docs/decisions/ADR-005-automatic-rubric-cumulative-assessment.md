# ADR-005: Mức rubric tự động và PCM tích lũy

Ngày 16/12/2026. Quyết định triển khai theo yêu cầu người dùng trong phiên làm việc.

## Quyết định

Giữ engine verdict/lỗi đầu tiên và thêm bước đọc toàn bộ bài để cấp mức theo
`student-answer-v1`. Hệ thống tự cập nhật từ mức hợp lệ, giáo viên kiểm tra tùy
chọn. Mỗi câu cập nhật một kỹ năng chính. Phản hồi lỗi không tự tạo observations
cho các skill khác. Không cấp điểm thành phần hay điểm tổng bài thi.

Lưu observation gốc theo student + attempt + question; retry/regrade cùng attempt
trả lại job đã lưu. Mỗi kỹ năng dùng joint EAP trên toàn bộ observations cùng
phiên bản, với prior N(0,1) một lần. Bốn cuts đổi EAP thành mastery 0–4. Các mức
rubric 0–4 và mastery 0–4 có ý nghĩa khác nhau.

U/lỗi model/cấp mức không hợp lệ không thành 0. Sau khi tất cả câu được xử lý,
chốt tập hợp hợp lệ một lần và giữ lý do bỏ qua. Tất cả câu bị bỏ qua thì giữ
nguyên mastery/evidence. Pending update được phục hồi sau restart, không gọi lại
model. Failed update có endpoint retry chỉ dùng mức và registry đã lưu.

Registry được đóng băng theo job. Thay nội dung cùng version hoặc trộn lịch sử
khác version bị từ chối; cần chuyển đổi dữ liệu có chủ đích. Công cụ tạo registry
prototype đánh dấu synthetic, không tuyên bố đã hiệu chuẩn thực nghiệm.

Các giá trị khởi tạo không có observation gốc không tham gia EAP. Chúng vẫn hiện
cho kỹ năng chưa có assessment mới. `assessment_details` cho biết nguồn, count,
EAP/SD và phiên bản; learning_history bổ sung các lượt chấm runtime đã hoàn tất.

## Phạm vi thay thế

Đây là quyết định mới cho luồng tự động, thay phần mâu thuẫn trong W06 Data Model,
W07 Acceptance, W08 grading design và PCM_System_Integration: nguồn mức xác nhận
tay, lấy trung bình mastery từng câu, hay chỉ dùng assessment gần nhất.
Endpoint PCM thủ công cũ được giữ cho registry legacy không có rubric_version;
không dùng nó để thay mức của một job tự động đã chốt.

Các thiết kế và số đo tháng 11/đầu tháng 12 được giữ là lịch sử. Tính toán PCM
đúng và test fake/replay pass không chứng minh AI cấp mức đúng, tham số đã hiệu
chuẩn, hay tác động học tập. Chapter 4 cần chạy AG03/AG04 và cập nhật SA01 trên
phiên bản này trước khi kết luận chất lượng.
