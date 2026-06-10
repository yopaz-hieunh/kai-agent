import logging
from openai import AsyncOpenAI
from shared.config import settings

logger = logging.getLogger(__name__)

class EmbeddingService:
    def __init__(self):
        # AsyncOpenAI will read OPENAI_API_KEY from environment/settings
        api_key = settings.OPENAI_API_KEY or None
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = settings.EMBEDDING_MODEL
        self.dimension = settings.EMBEDDING_DIMENSION

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """
        Embed a list of texts in batches to comply with OpenAI limits.
        If an API error occurs, raises the exception to be handled by the caller.
        """
        if not texts:
            return []

        # Fallback to mock embeddings if API key is not configured or is a mock/placeholder
        if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.startswith("mock") or "your_openai_api_key" in settings.OPENAI_API_KEY.lower():
            logger.warning("Using mock embeddings fallback (mock or empty key detected).")
            return [[0.01] * self.dimension for _ in texts]

        # OpenAI has a max input limit of 2048 arrays for embeddings.
        # We will use a safe batch size of 256.
        batch_size = 256
        embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            # Replace newlines in text as recommended by OpenAI guidelines
            cleaned_batch = [text.replace("\n", " ") for text in batch]
            
            response = await self.client.embeddings.create(
                model=self.model,
                input=cleaned_batch
            )
            # Response data is ordered matching the input batch
            for item in response.data:
                embeddings.append(item.embedding)

        return embeddings

    async def embed_single(self, text: str) -> list[float]:
        """Embed a single text."""
        result = await self.embed_texts([text])
        return result[0] if result else []
