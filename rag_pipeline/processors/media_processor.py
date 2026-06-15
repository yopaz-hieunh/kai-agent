import os
import struct
import logging
from openai import AsyncOpenAI
from rag_pipeline.processors.txt_processor import TXTProcessor
from shared.config import settings

logger = logging.getLogger(__name__)


def get_mp4_duration(file_path: str) -> float | None:
    try:
        with open(file_path, "rb") as f:
            def scan_atoms(offset, limit):
                f.seek(offset)
                while f.tell() < limit:
                    header = f.read(8)
                    if len(header) < 8:
                        break
                    size, box_type = struct.unpack(">I4s", header)
                    if size == 0:
                        break

                    if box_type == b"mvhd":
                        version = struct.unpack(">B", f.read(1))[0]
                        f.seek(3, 1)  # skip flags
                        if version == 1:
                            f.seek(16, 1)  # skip creation/modification time
                            timescale = struct.unpack(">I", f.read(4))[0]
                            duration = struct.unpack(">Q", f.read(8))[0]
                        else:
                            f.seek(8, 1)  # skip creation/modification time
                            timescale = struct.unpack(">I", f.read(4))[0]
                            duration = struct.unpack(">I", f.read(4))[0]
                        if timescale > 0:
                            return duration / timescale
                        return None

                    if box_type in (b"moov", b"trak", b"mdia"):
                        res = scan_atoms(f.tell(), f.tell() + size - 8)
                        if res is not None:
                            return res

                    f.seek(offset + size)
                    offset += size
                return None

            f.seek(0, 2)
            file_size = f.tell()
            return scan_atoms(0, file_size)
    except Exception as e:
        logger.warning(f"Error parsing MP4 duration: {e}")
        return None


def get_mp3_duration(file_path: str) -> float | None:
    try:
        with open(file_path, "rb") as f:
            header = f.read(10)
            if len(header) < 10:
                return None

            offset = 0
            if header[:3] == b"ID3":
                id3_size = (header[6] << 21) | (
                    header[7] << 14) | (header[8] << 7) | header[9]
                offset = 10 + id3_size
                f.seek(offset)

            f.seek(offset)
            data = f.read(4096)
            for i in range(len(data) - 3):
                if data[i] == 0xFF and (data[i+1] & 0xE0) == 0xE0:
                    br_index = data[i+2] >> 4
                    bitrates = [
                        0, 32000, 40000, 48000, 56000, 64000, 80000, 96000,
                        112000, 128000, 160000, 192000, 224000, 256000, 320000, 0
                    ]
                    bitrate = bitrates[br_index]
                    if bitrate > 0:
                        f.seek(0, 2)
                        file_size = f.tell()
                        audio_size = file_size - offset
                        duration = (audio_size * 8) / bitrate
                        return duration
                    break
    except Exception as e:
        logger.warning(f"Error parsing MP3 duration: {e}")
    return None


def get_media_duration(file_path: str) -> float | None:
    ext = os.path.splitext(file_path.lower())[1]
    if ext == ".mp3":
        return get_mp3_duration(file_path)
    elif ext == ".mp4":
        return get_mp4_duration(file_path)
    return None


class MediaProcessor(TXTProcessor):
    def __init__(self):
        super().__init__()
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY or None)
        self.transcription_cost = 0.0
        self.transcription_duration = 0.0

    async def extract_text(self, file_path: str) -> str:
        logger.info(
            f"[MediaProcessor] Starting media transcription for file: {file_path}")

        # Check if API key is not configured or is a mock/placeholder
        if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.startswith("mock") or "your_openai_api_key" in settings.OPENAI_API_KEY.lower():
            logger.warning(
                "Using mock transcription fallback (mock or empty key detected).")
            self.transcription_cost = 0.0
            self.transcription_duration = 60.0  # Mock 1 minute
            return "Nội dung giả định từ file âm thanh / video do chưa cấu hình OpenAI API Key chính thức."

        model = settings.TRANSCRIPTION_MODEL.lower()
        transcript = ""
        duration = 0.0
        success = False

        logger.info(
            f"[MediaProcessor] Requesting json transcription with model {settings.TRANSCRIPTION_MODEL}")
        with open(file_path, "rb") as media_file:
            result = await self.client.audio.transcriptions.create(
                model=settings.TRANSCRIPTION_MODEL,
                file=media_file,
                response_format="json"
            )
        if isinstance(result, dict):
            transcript = result.get("text", "").strip()
        else:
            transcript = getattr(result, "text", "").strip()

        # Programmatically parse media duration
        parsed_duration = get_media_duration(file_path)
        if parsed_duration is not None:
            duration = parsed_duration
            logger.info(
                f"[MediaProcessor] Programmatically determined media duration: {duration:.2f}s")
        else:
            duration = 0.0
            logger.warning(
                "[MediaProcessor] Could not programmatically determine media duration.")

        if not transcript:
            raise ValueError("Không tìm thấy lời nói trong file media")

        self.transcription_duration = duration

        # Calculate cost:
        # - gpt-4o-mini-transcribe: $0.003 / minute
        # - whisper-1, gpt-4o-transcribe: $0.006 / minute
        rate_per_minute = 0.006
        if "gpt-4o-mini" in model:
            rate_per_minute = 0.003
        elif "gpt-4o" in model:
            rate_per_minute = 0.006

        duration_minutes = duration / 60.0
        self.transcription_cost = duration_minutes * rate_per_minute

        logger.info(
            f"[MediaProcessor] Transcription complete. Duration: {duration:.2f}s, Cost: ${self.transcription_cost:.6f}")
        return transcript

    async def create_parent_chunks(self, content: str, file_name: str):
        chunks = await super().create_parent_chunks(content, file_name)
        for chunk in chunks:
            chunk.metadata["type"] = "media"
        return chunks
