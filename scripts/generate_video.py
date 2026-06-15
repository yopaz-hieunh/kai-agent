import cv2
import numpy as np
from gtts import gTTS
import subprocess
import os

# ==========================================
# CẤU HÌNH THÔNG SỐ
# ==========================================
video_file_temp = "test_data/temp_video.mp4"
audio_file = "test_data/test_audio.mp3"
final_output = "test_data/BuildMore_CCTV_Alert.mp4"

width, height = 1280, 720
fps = 24
duration = 22  # Thời lượng video (giây) - khớp với độ dài audio đọc

# Nội dung Audio
audio_text = """
Cảnh báo khẩn cấp từ trung tâm điều hành. 
Hệ thống camera AI nhận diện cần cẩu tháp số 2 tại khu vực Zone 3 đang cẩu vượt tải trọng an toàn. 
Yêu cầu thầu phụ Hưng Thịnh lập tức dừng hoạt động. 
Chỉ huy trưởng vui lòng kiểm tra lại giấy chứng nhận kiểm định mã D một không hai trên hệ thống. 
Yêu cầu báo cáo lại trong vòng 30 phút.
"""

# ==========================================
# BƯỚC 1: TẠO FILE AUDIO BẰNG gTTS
# ==========================================
print("1. Đang tạo Audio cảnh báo...")
tts = gTTS(text=audio_text, lang='vi', slow=False)
tts.save(audio_file)

# ==========================================
# BƯỚC 2: RENDER KHUNG HÌNH (VIDEO VISUALS)
# ==========================================
print("2. Đang render các khung hình camera CCTV giả lập...")
fourcc = cv2.VideoWriter_fourcc(*'mp4v')
out = cv2.VideoWriter(video_file_temp, fourcc, fps, (width, height))

total_frames = fps * duration

for frame_idx in range(total_frames):
    # Tạo nền xám đậm giả lập màn hình camera đêm
    frame = np.ones((height, width, 3), dtype=np.uint8) * 40

    # Vẽ viền và lưới giả lập HUD camera
    cv2.rectangle(frame, (20, 20), (width-20, height-20), (100, 100, 100), 2)
    cv2.line(frame, (width//2, 20), (width//2, height-20), (60, 60, 60), 1)
    cv2.line(frame, (20, height//2), (width-20, height//2), (60, 60, 60), 1)

    # Thêm Text Metadata (Dành cho mô hình Vision đọc)
    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(frame, "CAM-04: METRO BEN THANH - ZONE 3",
                (40, 60), font, 0.8, (255, 255, 255), 2)

    # Giả lập thời gian chạy liên tục trên frame
    seconds = frame_idx // fps
    time_str = f"DATE: 26/05/2026 - 14:30:{seconds:02d}"
    cv2.putText(frame, time_str, (850, 60), font, 0.8, (255, 255, 255), 2)

    # Hiệu ứng cảnh báo nhấp nháy đỏ (1 giây hiện, 1 giây tắt)
    if (frame_idx // fps) % 2 == 0:
        cv2.putText(frame, "[WARNING] TOWER CRANE OVERLOAD",
                    (250, 350), font, 1.5, (0, 0, 255), 4)
        cv2.putText(frame, "ACTION REQUIRED - CHECK DOC ID: D102",
                    (280, 420), font, 1.2, (0, 165, 255), 3)

    out.write(frame)

out.release()

# ==========================================
# BƯỚC 3: GHÉP AUDIO VÀ VIDEO (DÙNG FFMPEG)
# ==========================================
print("3. Đang ghép Audio và Video...")
command = [
    "ffmpeg", "-y",
    "-i", video_file_temp,
    "-i", audio_file,
    "-c:v", "copy",
    "-c:a", "aac",
    "-strict", "experimental",
    final_output
]

# Chạy lệnh ffmpeg ẩn output
subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# Dọn dẹp file tạm
os.remove(video_file_temp)
os.remove(audio_file)

print(f"✅ Hoàn tất! File video Multi-modal RAG đã lưu tại: {final_output}")
