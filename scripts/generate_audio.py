from gtts import gTTS
from pydub import AudioSegment
import os

# 1. Kịch bản văn bản
text = """
Chào tất cả anh em Ban chỉ huy và các tổ đội. Chúng ta bắt đầu cuộc họp giao ban tuần của hệ thống BuildMore. Nội dung hôm nay gồm 3 phần: Rà soát hồ sơ an toàn, Phân bổ nhân sự tuần tới, và Nhắc nhở tiêu chuẩn kỹ thuật. Đề nghị thư ký ghi âm toàn bộ cuộc họp để đưa vào hệ thống lưu trữ.

Phần 1: Rà soát Hồ sơ An toàn. Trước tiên, tôi cần phê bình bộ phận hồ sơ của nhà thầu Công ty Xây dựng Hòa Bình tại dự án Landmark 81. Cái Giấy phép làm việc trên cao mã D101 của các anh đã bị hệ thống trả về đến 2 lần. Lý do cực kỳ cơ bản: Thiếu chữ ký của Giám đốc dự án và phát hiện giấy khám sức khỏe của công nhân đã quá hạn 6 tháng. Yêu cầu làm lại ngay trong chiều nay. Tiếp theo, tại dự án Metro Bến Thành, thầu phụ Điện nước Hưng Thịnh chú ý: Giấy Chứng nhận kiểm định máy cẩu mã D102 của các anh chỉ còn đúng 2 ngày nữa là hết hạn. Yêu cầu liên hệ đơn vị kiểm định độc lập gia hạn ngay lập tức, nếu quá hạn tôi sẽ khóa thẻ không cho cẩu hoạt động. Riêng dự án Sân bay Long Thành, nhà thầu Coteccons đang chậm nộp Báo cáo Đánh giá tác động môi trường Quý 2. Đây là hồ sơ bắt buộc, yêu cầu bổ sung gấp.

Phần 2: Phân bổ Nhân sự và Thiết bị. Về biểu đồ nhân lực tuần tới, quản lý các site chú ý cập nhật app BuildMore. Anh Michael Smith, thợ điện chính, sẽ tiếp tục bám trụ tại Landmark 81 từ ngày 20 đến ngày 25 tháng 5. Lời nhắn cho anh Michael là phải tập trung sớm ở cổng số 2 để nghe phổ biến an toàn riêng. Anh Robert Johnson, tổ trưởng thợ nề và cốp pha, sẽ được điều động sang Metro Bến Thành trong ngày 21 tháng 5. Kỹ sư Emily Nguyen sẽ phụ trách khảo sát tại Cầu Thủ Thiêm từ ngày 22 đến 28 tháng 5. Chú ý mang theo bản vẽ thiết kế cập nhật phiên bản 2.4. Hiện tại trên hệ thống đang có thợ hàn 3G William Davis và Giám sát an toàn Sarah Wilson đang trống lịch từ ngày 22 tháng 5. Đội nào cần tăng cường thì mở app BuildMore để book người.

Phần 3: Nhắc lại Tiêu chuẩn Kỹ thuật và Quy tắc An toàn. Dạo gần đây thời tiết rất thất thường, tôi nhắc lại bộ quy chuẩn BM-HSE-2026. Thứ nhất, về làm việc trên cao: Bất cứ ai làm việc ở độ cao từ 2 mét trở lên bắt buộc phải mang dây an toàn toàn thân loại 2 móc. Nhấn mạnh là cấm tuyệt đối đai an toàn móc bụng. Nếu sức gió đo được vượt quá cấp 5, tương đương 10 phẩy 8 mét trên giây, thì toàn bộ công trường phải dừng thi công ngay. Thứ hai, an toàn điện: Tổ cơ điện rà soát lại toàn bộ tủ điện. Bắt buộc lắp cầu dao chống giật ELCB có dòng rò tối đa 30mA và thời gian cắt mạch không quá 0.1 giây. Thứ ba, kỹ thuật bê tông: Mác bê tông tối thiểu cho Cột và Vách thang máy phải là M350, với độ sụt duy trì từ 14 đến 16 centimet. Về thời gian tháo dỡ cốp pha, đối với các bản sàn chịu lực có khẩu độ từ 2 mét đến 8 mét, ví dụ như nhịp 5.5 mét chúng ta đang làm, bắt buộc phải đợi đủ 10 ngày cho bê tông đạt 70 phần trăm cường độ mới được tháo dỡ. Cuối cùng, nếu xảy ra bất cứ sự cố nào, người phát hiện phải báo ngay cho Chỉ huy trưởng trong vòng 30 phút. Sau đó, Chỉ huy trưởng có tối đa 2 giờ để lập báo cáo nhanh theo mẫu BM-05 gửi về phòng HSE Tổng công ty. Buổi họp kết thúc. Mọi người chú ý an toàn.
"""

print("Đang tạo audio gốc (Text-to-Speech)...")
tts = gTTS(text, lang='vi')
tts.save("base_audio.mp3")

print("Đang xử lý độ dài để đạt dung lượng ~20MB...")
# Load audio gốc
audio = AudioSegment.from_mp3("base_audio.mp3")
