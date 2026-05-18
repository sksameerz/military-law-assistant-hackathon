import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file
load_dotenv()

# Paths
BASE_DIR = Path(__file__).parent
PDF_DIR = BASE_DIR / "pdfs"
INDEX_DIR = BASE_DIR / "models"
INDEX_DIR.mkdir(exist_ok=True, parents=True)

SBERT_MODEL = "all-MiniLM-L6-v2"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

# Gemma 4 Models (Hackathon Edition)
MODEL_LOCAL = "gemma4:31b"         # Local Ollama 31B for high-fidelity offline reasoning
MODEL_CLOUD = "gemma-4-31b-it"     # Cloud Google API for demo stability

# API Keys
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

OLLAMA_TEMPERATURE = 0.1

RETRIEVAL_TOP_K = 20
AGENT_TRACE_LOG = BASE_DIR / "agent_trace.log"
