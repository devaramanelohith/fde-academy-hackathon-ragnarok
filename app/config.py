"""Settings. Everything the assistant knows comes from DATA_DIR at start-up; nothing about a claim,
a rate or a limit is written into the code."""
import datetime as dt
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# Read app/.env if it exists. A variable already set in the environment wins.
_ENV = os.path.join(HERE, ".env")
if os.path.exists(_ENV):
    for _line in open(_ENV, encoding="utf-8-sig"):
        _key, _eq, _val = _line.strip().partition("=")
        if _eq and not _key.startswith("#") and _val.strip():
            os.environ.setdefault(_key.strip(), _val.strip())

DATA_DIR = os.path.abspath(os.environ.get("DATA_DIR", os.path.join(HERE, "..", "data")))
DOCS_DIR = os.path.join(DATA_DIR, "documents")
DB_PATH = os.path.join(DATA_DIR, "database", "lanesure_claims.db")
CACHE_DIR = os.environ.get("CACHE_DIR", os.path.join(HERE, "cache"))

# The scenario date. "Today" in any question means this date (hackathon/DATA.md).
TODAY = dt.date.fromisoformat(os.environ.get("SCENARIO_DATE", "2026-12-18"))

G = "https://generativelanguage.googleapis.com/v1beta/openai/"
Q = "https://api.groq.com/openai/v1"
# Order matters: Gemini's free tier first; Groq's 100 requests a day per model are kept as the reserve.
DEFAULT_CHAIN = (f"{G}|gemini-3-flash-preview|GEMINI_API_KEY,{G}|gemini-2.5-flash|GEMINI_API_KEY,"
                 f"{Q}|openai/gpt-oss-120b|GROQ_API_KEY,{G}|gemini-3.5-flash-lite|GEMINI_API_KEY,"
                 f"{G}|gemini-3.1-flash-lite|GEMINI_API_KEY,{Q}|qwen/qwen3.8-27b|GROQ_API_KEY,{Q}|openai/gpt-oss-20b|GROQ_API_KEY,"
                 "https://openrouter.ai/api/v1|google/gemma-4-31b-it:free|OPENROUTER_API_KEY")
DEFAULT_VISION_CHAIN = (f"{G}|gemini-2.5-flash|GEMINI_API_KEY,{G}|gemini-3-flash-preview|GEMINI_API_KEY,"
                        f"{G}|gemini-3.5-flash-lite|GEMINI_API_KEY,{G}|gemini-3.1-flash-lite|GEMINI_API_KEY")


# Small, fast models for translating a question and rewriting it as a search query: a separate quota from the answer models.
DEFAULT_FAST_CHAIN = (f"{G}|gemini-3.1-flash-lite|GEMINI_API_KEY,{G}|gemini-3.5-flash-lite|GEMINI_API_KEY,"
                      f"{Q}|openai/gpt-oss-20b|GROQ_API_KEY,{Q}|qwen/qwen3.8-27b|GROQ_API_KEY")


def chain(name, default):
    raw = os.environ.get(name) or default
    return [m.split("|") for m in raw.split(",") if m.count("|") == 2]


LLM_CHAIN = chain("LLM_CHAIN", DEFAULT_CHAIN)
VISION_CHAIN = chain("VISION_CHAIN", DEFAULT_VISION_CHAIN)
FAST_CHAIN = chain("FAST_CHAIN", DEFAULT_FAST_CHAIN)
STRONG_MODELS = int(os.environ.get("STRONG_MODELS", "3"))  # how many models at the head of LLM_CHAIN count as strong
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "whisper-large-v3")
USE_EMBEDDINGS = os.environ.get("USE_EMBEDDINGS", "1") == "1"
EMBED_MODEL = os.environ.get("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
