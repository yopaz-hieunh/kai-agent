import io
import os
import fitz  # PyMuPDF
import base64
import logging
import pymupdf4llm
from PIL import Image
from pdf2image import convert_from_path
from typing import List
from openai import AsyncOpenAI
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag_pipeline.processors.base import BaseProcessor, ParentChunkData
from shared.config import settings

logger = logging.getLogger(__name__)


class PDFProcessor(BaseProcessor):
    def __init__(self):
        super().__init__()
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY or None)

    async def extract_text(self, file_path: str) -> str:
        """
        Iterates through pages and applies hybrid routing:
        - If Native PDF text is present, extract markdown using pymupdf4llm.
        - If Scanned/Image-heavy, convert page to image and use GPT-4o-mini Vision to OCR.
        """
        doc = fitz.open(file_path)
        page_contents = []
        logger.info(
            f"[PDF Processor] Starting extraction on '{file_path}'. Total pages: {doc.page_count}")

        try:
            for page_num in range(doc.page_count):
                page = doc[page_num]

                # Check character count and image area
                text = page.get_text()
                char_count = len(text.strip())

                # Calculate image coverage ratio
                page_area = page.rect.width * page.rect.height
                image_area = 0
                image_ratio = 0.0

                if page_area > 0:
                    try:
                        image_info = page.get_image_info(rects=True)
                        for img in image_info:
                            bbox = img.get("bbox")
                            if bbox:
                                w = bbox[2] - bbox[0]
                                h = bbox[3] - bbox[1]
                                image_area += w * h
                        image_ratio = min(image_area / page_area, 1.0)
                    except Exception:
                        # Fallback count-based ratio estimation
                        images = page.get_images()
                        if images:
                            image_ratio = 0.9 if char_count < 100 else 0.4

                # Thresholds: char_count < 50 OR (image_ratio > 0.6 AND char_count < 200) -> Scanned PDF
                is_scanned = char_count < 50 or (
                    image_ratio > 0.6 and char_count < 200)

                logger.info(
                    f"[PDF Processor] Page {page_num + 1}/{doc.page_count}: char_count={char_count}, image_ratio={image_ratio:.2f} -> Routing: {'SCANNED/OCR' if is_scanned else 'NATIVE'}")

                page_md = ""
                if not is_scanned:
                    # Native PDF: Use pymupdf4llm for high quality Markdown conversion of the page
                    logger.debug(
                        f"[PDF Processor] Page {page_num + 1}: Extracting native markdown...")
                    try:
                        page_md = pymupdf4llm.to_markdown(
                            doc, pages=[page_num])
                    except Exception as e:
                        logger.warning(
                            f"[PDF Processor] Page {page_num + 1}: pymupdf4llm failed, using fallback parser. Error: {e}")
                        # Fallback to standard PyMuPDF text if pymupdf4llm fails
                        page_md = page.get_text("markdown") or text
                else:
                    # Scanned PDF: Render page to image and run OpenAI Vision API
                    logger.info(
                        f"[PDF Processor] Page {page_num + 1}: Running pdf2image conversion for OCR...")
                    pil_images = convert_from_path(
                        file_path,
                        first_page=page_num + 1,
                        last_page=page_num + 1
                    )

                    if pil_images:
                        logger.info(
                            f"[PDF Processor] Page {page_num + 1}: Sending image to GPT Vision API...")
                        img_byte_arr = io.BytesIO()
                        pil_images[0].save(img_byte_arr, format='JPEG')
                        base64_img = base64.b64encode(
                            img_byte_arr.getvalue()).decode('utf-8')

                        page_md = await self._ocr_page_via_gpt(base64_img)
                        logger.debug(
                            f"[PDF Processor] Page {page_num + 1}: GPT Vision OCR complete.")

                # Prepend page marker
                page_header = f"\n\n--- TRANG {page_num + 1} ---\n"
                page_contents.append(page_header + page_md.strip())

            return "".join(page_contents)

        finally:
            doc.close()

    async def _ocr_page_via_gpt(self, base64_image: str) -> str:
        """Call GPT-4o Vision to convert page image into markdown."""
        if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.startswith("mock") or "your_openai_api_key" in settings.OPENAI_API_KEY.lower():
            return "# Mock OCR Output\nThis is a mock scanned page content since no OPENAI_API_KEY is configured."

        response = await self.client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Hãy chuyển hình ảnh trang tài liệu quét (scanned page) này thành định dạng Markdown có cấu trúc sạch sẽ. Giữ nguyên ngôn ngữ gốc của tài liệu. Chỉ trả về nội dung Markdown, không thêm bất kỳ lời dẫn hay giải thích nào khác."
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_image}"
                            }
                        }
                    ]
                }
            ]
        )
        return response.choices[0].message.content or ""

    async def create_parent_chunks(self, content: str, file_name: str) -> List[ParentChunkData]:
        """Splits raw PDF extracted markdown text into parent chunks."""
        splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name="o200k_base",
            model_name="text-embedding-3-small",
            chunk_size=settings.MAX_PARENT_TOKENS,
            chunk_overlap=settings.PARENT_OVERLAP_TOKENS,
            separators=["\n\n--- TRANG ", "\n\n", "\n", " ", ""]
        )

        chunks = splitter.split_text(content)

        parent_chunks = []
        for idx, chunk_content in enumerate(chunks):
            metadata = {"source": file_name, "type": "pdf"}
            parent_chunks.append(
                ParentChunkData(content=chunk_content,
                                chunk_index=idx, metadata=metadata)
            )

        return parent_chunks
