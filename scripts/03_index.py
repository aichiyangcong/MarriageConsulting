# scripts/03_index.py
import json
import chromadb
from llama_index.core import Document, VectorStoreIndex, StorageContext
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.anthropic import Anthropic
from llama_index.core import Settings
import sys
import os

# 添加父目录到路径以导入config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import *

def build_index():
    print("正在配置embedding模型...")
    # 1. 配置embedding模型（中文）
    Settings.embed_model = HuggingFaceEmbedding(
        model_name=EMBEDDING_MODEL
    )
    Settings.llm = Anthropic(model=LLM_MODEL, api_key=ANTHROPIC_API_KEY)

    print("正在加载chunks...")
    # 2. 加载chunks
    with open("./data/chunks.json", "r", encoding="utf-8") as f:
        chunks = json.load(f)

    print(f"加载了 {len(chunks)} 个文档块")

    # 3. 转换为LlamaIndex Document对象（带元数据）
    documents = []
    for chunk in chunks:
        doc = Document(
            text=chunk["text"],
            metadata={
                "source": chunk["channel"],  # 使用频道作为来源
                "filename": chunk["doc_filename"],
                "title": chunk["doc_title"],
                "guest": chunk["guest"],
                "chunk_id": chunk["chunk_id"],
            },
            excluded_llm_metadata_keys=["chunk_id", "filename"],  # 不发给LLM
            excluded_embed_metadata_keys=["chunk_id", "filename"],  # 不参与embedding
        )
        documents.append(doc)

    print(f"转换为 {len(documents)} 个Document对象")

    print("正在创建ChromaDB向量存储...")
    # 4. 创建ChromaDB向量存储
    chroma_client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
    chroma_collection = chroma_client.get_or_create_collection("interviews")
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    print("正在建立索引（这可能需要几分钟）...")
    # 5. 建立索引（这一步会自动做embedding）
    index = VectorStoreIndex.from_documents(
        documents,
        storage_context=storage_context,
        show_progress=True,
    )

    print("✅ 索引构建完成")
    return index

if __name__ == "__main__":
    build_index()
