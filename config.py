# config.py
import os

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
CHROMA_DB_PATH = "./chroma_db"
RAW_DOCS_PATH = "./data/raw"
CHUNK_SIZE = 512       # tokens
CHUNK_OVERLAP = 64     # tokens
TOP_K = 10             # 检索返回数量
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"  # 多语言embedding，更小更快
LLM_MODEL = "claude-sonnet-4-20250514"       # 检索+生成都用
