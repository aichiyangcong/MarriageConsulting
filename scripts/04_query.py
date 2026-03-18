# scripts/04_query.py
import json
import chromadb
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.anthropic import Anthropic
from llama_index.core import Settings
import sys
import os

# 添加父目录到路径以导入config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import *

# ========== Prompt 模板 ==========

OUTLINE_PROMPT = """你是一位资深的内容编辑。根据以下从多个访谈节目中检索到的片段，
针对用户的问题，生成一篇小作文的写作大纲。

要求：
1. 大纲包含3-5个要点
2. 每个要点标注它来自哪个/哪些访谈来源
3. 如果不同来源的观点有分歧，明确标出
4. 如果检索到的内容不足以回答问题，诚实说明

用户问题：{query}

检索到的访谈片段：
{context}

请输出JSON格式的大纲：
{{
  "title": "作文标题",
  "can_answer": true/false,
  "points": [
    {{
      "heading": "要点标题",
      "sources": ["来源1", "来源2"],
      "key_content": "这个要点要讲什么",
      "has_disagreement": false
    }}
  ],
  "insufficient_info": "如果信息不足，说明缺什么"
}}
"""

ESSAY_PROMPT = """你是一位优秀的内容写作者。根据以下大纲和原始访谈片段，
写一篇800-1500字的小作文。

写作要求：
1. 文章要有清晰的结构，读起来流畅自然
2. 综合多个来源的观点，不是简单罗列
3. 每个关键观点后面用【来源：节目名】标注出处
4. 如果不同嘉宾有不同看法，要对比呈现
5. 最后用一段话做总结

大纲：
{outline}

原始访谈片段（用于引用原文细节）：
{context}

请直接输出作文正文：
"""

def load_index():
    """加载已有索引"""
    print("正在加载embedding模型...")
    Settings.embed_model = HuggingFaceEmbedding(model_name=EMBEDDING_MODEL)
    Settings.llm = Anthropic(model=LLM_MODEL, api_key=ANTHROPIC_API_KEY)

    print("正在连接ChromaDB...")
    chroma_client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
    chroma_collection = chroma_client.get_collection("interviews")
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)

    print("正在加载索引...")
    index = VectorStoreIndex.from_vector_store(vector_store)
    print("✅ 索引加载完成\n")
    return index

def retrieve(index, query: str, top_k: int = TOP_K):
    """检索相关片段"""
    retriever = index.as_retriever(similarity_top_k=top_k)
    nodes = retriever.retrieve(query)

    # 格式化检索结果，附带来源信息
    context_parts = []
    for i, node in enumerate(nodes):
        source = node.metadata.get("source", "未知来源")
        title = node.metadata.get("title", "")
        source_label = f"{source}"

        context_parts.append(
            f"--- 片段 {i+1} [来源: {source_label}] ---\n{node.text}\n"
        )

    return "\n".join(context_parts), nodes

def generate_essay(query: str, index):
    """两步生成：先大纲，再作文"""
    llm = Anthropic(model=LLM_MODEL, api_key=ANTHROPIC_API_KEY)

    # Step 1: 检索
    print("🔍 正在检索相关片段...")
    context, nodes = retrieve(index, query)
    print(f"📚 检索到 {len(nodes)} 个相关片段\n")

    # Step 2: 生成大纲
    print("📝 正在生成大纲...")
    outline_prompt = OUTLINE_PROMPT.format(query=query, context=context)
    outline_response = llm.complete(outline_prompt)
    outline = outline_response.text
    print(f"大纲生成完成\n{outline}\n")

    # Step 3: 基于大纲生成作文
    print("✍️  正在生成作文...")
    essay_prompt = ESSAY_PROMPT.format(outline=outline, context=context)
    essay_response = llm.complete(essay_prompt)
    essay = essay_response.text

    # Step 4: 附加引用来源汇总
    sources_used = set()
    for node in nodes:
        source = node.metadata.get("source", "未知来源")
        sources_used.add(source)

    references = "\n\n---\n📖 引用来源：\n"
    for s in sorted(sources_used):
        references += f"  • {s}\n"

    return essay + references

# ========== 主入口 ==========

if __name__ == "__main__":
    index = load_index()

    while True:
        query = input("\n🎤 请输入你的问题（输入 q 退出）：\n> ")
        if query.strip().lower() == "q":
            break

        print("\n⏳ 正在生成作文...\n")
        result = generate_essay(query, index)
        print("=" * 60)
        print(result)
        print("=" * 60)
