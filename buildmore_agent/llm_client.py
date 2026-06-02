import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.globals import set_llm_cache
from langchain_core.caches import InMemoryCache
from langfuse.langchain import CallbackHandler
from openai import OpenAI
import warnings

# Suppress cosmetic Pydantic warnings triggered by Langfuse telemetry serialization
warnings.filterwarnings("ignore", category=UserWarning, module="pydantic")

# Load .env file if present
load_dotenv()

# Verify that OPENAI_API_KEY is present
if not os.getenv("OPENAI_API_KEY"):
    import warnings
    warnings.warn("OPENAI_API_KEY is not set in the environment or .env file.")

# Enable in-memory cache globally
set_llm_cache(InMemoryCache())

# Initialize the model as gpt-5.4-nano
llm = ChatOpenAI(model="gpt-5.4-nano", temperature=0)

# Initialize Langfuse tracing via environment variables auto-discovery
langfuse_handler = None
if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
    try:
        # CallbackHandler automatically loads keys and host from the environment
        langfuse_handler = CallbackHandler()
        print(
            "\033[92m[✓] Langfuse tracing callback handler successfully initialized.\033[0m")
    except Exception as e:
        print(f"\033[93m⚠️ Failed to initialize Langfuse: {str(e)}\033[0m")

_openai_client = None


def get_openai_client():
    global _openai_client
    if _openai_client is None:
        _openai_client = OpenAI()
    return _openai_client
