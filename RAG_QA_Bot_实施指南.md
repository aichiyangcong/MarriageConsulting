# 访谈问答机器人 — 实施指南

## 技术栈确认

| 组件 | 选型 | 说明 |
|------|------|------|
| 编排框架 | LlamaIndex | 原生RAG支持最好 |
| 向量库 | ChromaDB | 本地零配置，原型阶段够用 |
| LLM | Claude API (Sonnet) | 检索用Sonnet省成本，最终生成可切Opus |
| Embedding | text-embedding-3-small (OpenAI) 或 BAAI/bge-large-zh-v1.5 | 中文文档建议用bge中文模型 |
| 运行环境 | 本地 Mac | Python 3.11+ |

---

## Phase 0: 环境搭建（Day 1）

### 0.1 创建项目

```bash
mkdir interview-qa-bot && cd interview-qa-bot
python -m venv .venv
source .venv/bin/activate

# 核心依赖
pip install llama-index llama-index-llms-anthropic llama-index-embeddings-huggingface
pip install chromadb python-docx jieba

# 可选：如果用OpenAI embedding
# pip install llama-index-embeddings-openai
```

### 0.2 项目结构

```
interview-qa-bot/
├── data/
│   └── raw/                  # 放600个docx文件
├── scripts/
│   ├── 01_extract.py         # 文档提取+清洗
│   ├── 02_chunk.py           # 智能分块
│   ├── 03_index.py           # 建立向量索引
│   └── 04_query.py           # 问答入口
├── prompts/
│   ├── essay_outline.txt     # 大纲生成prompt
│   └── essay_write.txt       # 作文生成prompt
├── chroma_db/                # ChromaDB持久化目录
├── config.py                 # 配置文件
└── app.py                    # Gradio/Streamlit简易UI
```

### 0.3 配置文件

```python
# config.py
import os

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
CHROMA_DB_PATH = "./chroma_db"
RAW_DOCS_PATH = "./data/raw"
CHUNK_SIZE = 512       # tokens
CHUNK_OVERLAP = 64     # tokens
TOP_K = 10             # 检索返回数量
EMBEDDING_MODEL = "BAAI/bge-large-zh-v1.5"  # 中文embedding
LLM_MODEL = "claude-sonnet-4-20250514"       # 检索+生成都用
```

---

## Phase 1: 文档提取与清洗（Day 2-3）

### 1.1 提取文本 + 元数据

访谈文档的文件名通常包含节目、嘉宾、日期等信息。先把这些结构化。

```python
# scripts/01_extract.py
import os
import re
from docx import Document
from dataclasses import dataclass, asdict
import json

@dataclass
class InterviewDoc:
    filename: str
    title: str           # 从文件名或文档标题提取
    guest: str           # 嘉宾名（如果能从文件名/内容提取）
    date: str            # 日期（如果有）
    full_text: str       # 完整文本
    paragraphs: list     # 按段落切分的列表

def extract_docx(filepath: str) -> InterviewDoc:
    """提取单个docx文件的文本和元数据"""
    doc = Document(filepath)
    filename = os.path.basename(filepath)

    # 提取所有段落文本
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    full_text = "\n".join(paragraphs)

    # ⚠️ 这里的元数据提取逻辑需要根据你的文件名规律定制
    # 例如文件名格式: "节目名_嘉宾_20240101.docx"
    title = filename.replace(".docx", "")
    guest = ""   # 根据你的实际文件名格式解析
    date = ""    # 同上

    return InterviewDoc(
        filename=filename,
        title=title,
        guest=guest,
        date=date,
        full_text=full_text,
        paragraphs=paragraphs,
    )

def batch_extract(docs_dir: str, output_path: str):
    """批量提取所有文档"""
    results = []
    for fname in os.listdir(docs_dir):
        if not fname.endswith(".docx") or fname.startswith("~$"):
            continue
        filepath = os.path.join(docs_dir, fname)
        try:
            doc = extract_docx(filepath)
            results.append(asdict(doc))
            print(f"✅ {fname}")
        except Exception as e:
            print(f"❌ {fname}: {e}")

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n共提取 {len(results)} 个文档")

if __name__ == "__main__":
    batch_extract("./data/raw", "./data/extracted.json")
```

### 1.2 你需要人工确认的事

跑完提取脚本后，打开 `extracted.json` 抽查10-20个文档：

1. **文本是否完整？** 有没有丢段落、乱码
2. **文件名有规律吗？** 如果有，就能自动提取元数据（节目名、嘉宾等）
3. **对话格式是什么样？** 是"主持人：xxx / 嘉宾：xxx"，还是没有明确标识？

这些信息直接决定下一步的chunking策略。

---

## Phase 2: 智能分块（Day 3-4）

### 2.1 访谈文本专用Chunking策略

访谈文本不能用通用的按token数切分，要按对话轮次切。

```python
# scripts/02_chunk.py
import re
import json
from dataclasses import dataclass

@dataclass
class Chunk:
    doc_filename: str    # 来源文档
    doc_title: str       # 节目/文档标题
    guest: str           # 嘉宾
    chunk_id: str        # 唯一ID
    text: str            # chunk内容
    summary: str         # 可选：chunk摘要（后续用LLM生成）
    chunk_type: str      # "qa_turn" | "monologue" | "paragraph"

def split_by_speaker_turns(text: str, min_chunk_len=100, max_chunk_len=2000):
    """
    按说话人轮次切分访谈文本

    识别模式：
    - "主持人：" / "嘉宾：" / "张三："
    - "Q:" / "A:"
    - 其他自定义模式

    ⚠️ 需要根据你的实际文本格式调整正则
    """
    # 常见的说话人标识模式
    speaker_pattern = re.compile(
        r'^([\u4e00-\u9fff]{2,4}[：:]|[A-Za-z]+[：:]|主持人[：:]|嘉宾[：:]|Q[：:]|A[：:])',
        re.MULTILINE
    )

    # 按说话人切分
    splits = speaker_pattern.split(text)

    # 重组：将说话人标识和内容合并
    chunks = []
    current_chunk = ""

    for i, segment in enumerate(splits):
        segment = segment.strip()
        if not segment:
            continue

        if speaker_pattern.match(segment + "："):
            # 这是一个说话人标识，开始新的可能的chunk
            if current_chunk and len(current_chunk) >= min_chunk_len:
                chunks.append(current_chunk)
                current_chunk = segment
            else:
                current_chunk += "\n" + segment if current_chunk else segment
        else:
            current_chunk += segment

        # 如果当前chunk太长，强制切分
        if len(current_chunk) > max_chunk_len:
            chunks.append(current_chunk)
            current_chunk = ""

    if current_chunk and len(current_chunk) >= min_chunk_len:
        chunks.append(current_chunk)

    return chunks

def fallback_paragraph_chunking(text: str, chunk_size=500, overlap=50):
    """
    备选方案：如果文本没有明确的说话人标识，按段落+滑动窗口切分
    """
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]

    chunks = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) > chunk_size and current:
            chunks.append(current)
            # 保留overlap
            words = current.split()
            current = " ".join(words[-overlap:]) + "\n" + para if overlap else para
        else:
            current += ("\n" + para if current else para)
    if current:
        chunks.append(current)

    return chunks

def process_all_docs(extracted_path: str, output_path: str):
    """处理所有提取的文档，生成chunks"""
    with open(extracted_path, "r", encoding="utf-8") as f:
        docs = json.load(f)

    all_chunks = []
    for doc in docs:
        text = doc["full_text"]

        # 先尝试按说话人切分
        raw_chunks = split_by_speaker_turns(text)

        # 如果切分结果太少（说明可能没有说话人标识），用备选方案
        if len(raw_chunks) <= 2:
            raw_chunks = fallback_paragraph_chunking(text)

        for i, chunk_text in enumerate(raw_chunks):
            chunk = Chunk(
                doc_filename=doc["filename"],
                doc_title=doc["title"],
                guest=doc.get("guest", ""),
                chunk_id=f"{doc['filename']}__chunk_{i:03d}",
                text=chunk_text,
                summary="",   # Phase 2.2 填充
                chunk_type="qa_turn" if len(raw_chunks) > 2 else "paragraph"
            )
            all_chunks.append(chunk.__dict__)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)

    print(f"共生成 {len(all_chunks)} 个chunks，来自 {len(docs)} 个文档")

if __name__ == "__main__":
    process_all_docs("./data/extracted.json", "./data/chunks.json")
```

### 2.2 可选：为每个chunk生成摘要（提升检索质量）

```python
# 这一步可以后面再加，先跑通主流程
# 用Claude API为每个chunk生成一段规范化摘要
# 检索时匹配摘要embedding，生成时用原文
```

---

## Phase 3: 建立向量索引（Day 4-5）

```python
# scripts/03_index.py
import json
import chromadb
from llama_index.core import Document, VectorStoreIndex, StorageContext
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.anthropic import Anthropic
from llama_index.core import Settings

from config import *

def build_index():
    # 1. 配置embedding模型（中文）
    Settings.embed_model = HuggingFaceEmbedding(
        model_name=EMBEDDING_MODEL
    )
    Settings.llm = Anthropic(model=LLM_MODEL, api_key=ANTHROPIC_API_KEY)

    # 2. 加载chunks
    with open("./data/chunks.json", "r", encoding="utf-8") as f:
        chunks = json.load(f)

    # 3. 转换为LlamaIndex Document对象（带元数据）
    documents = []
    for chunk in chunks:
        doc = Document(
            text=chunk["text"],
            metadata={
                "source": chunk["doc_title"],
                "filename": chunk["doc_filename"],
                "guest": chunk["guest"],
                "chunk_id": chunk["chunk_id"],
            },
            excluded_llm_metadata_keys=["chunk_id", "filename"],  # 不发给LLM
            excluded_embed_metadata_keys=["chunk_id", "filename"],  # 不参与embedding
        )
        documents.append(doc)

    print(f"加载 {len(documents)} 个文档块")

    # 4. 创建ChromaDB向量存储
    chroma_client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
    chroma_collection = chroma_client.get_or_create_collection("interviews")
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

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
```

---

## Phase 4: 问答 + 作文生成（Day 5-7）⭐ 核心

```python
# scripts/04_query.py
import json
import chromadb
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.anthropic import Anthropic
from llama_index.core import Settings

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
3. 每个关键观点后面用【来源：节目名/嘉宾】标注出处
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
    Settings.embed_model = HuggingFaceEmbedding(model_name=EMBEDDING_MODEL)
    Settings.llm = Anthropic(model=LLM_MODEL, api_key=ANTHROPIC_API_KEY)

    chroma_client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
    chroma_collection = chroma_client.get_collection("interviews")
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)

    index = VectorStoreIndex.from_vector_store(vector_store)
    return index

def retrieve(index, query: str, top_k: int = TOP_K):
    """检索相关片段"""
    retriever = index.as_retriever(similarity_top_k=top_k)
    nodes = retriever.retrieve(query)

    # 格式化检索结果，附带来源信息
    context_parts = []
    for i, node in enumerate(nodes):
        source = node.metadata.get("source", "未知来源")
        guest = node.metadata.get("guest", "")
        source_label = f"{source}" + (f" - {guest}" if guest else "")

        context_parts.append(
            f"--- 片段 {i+1} [来源: {source_label}] ---\n{node.text}\n"
        )

    return "\n".join(context_parts), nodes

def generate_essay(query: str, index):
    """两步生成：先大纲，再作文"""
    llm = Anthropic(model=LLM_MODEL, api_key=ANTHROPIC_API_KEY)

    # Step 1: 检索
    context, nodes = retrieve(index, query)
    print(f"📚 检索到 {len(nodes)} 个相关片段\n")

    # Step 2: 生成大纲
    outline_prompt = OUTLINE_PROMPT.format(query=query, context=context)
    outline_response = llm.complete(outline_prompt)
    outline = outline_response.text
    print(f"📝 大纲生成完成\n{outline}\n")

    # Step 3: 基于大纲生成作文
    essay_prompt = ESSAY_PROMPT.format(outline=outline, context=context)
    essay_response = llm.complete(essay_prompt)
    essay = essay_response.text

    # Step 4: 附加引用来源汇总
    sources_used = set()
    for node in nodes:
        source = node.metadata.get("source", "未知来源")
        guest = node.metadata.get("guest", "")
        sources_used.add(f"{source}" + (f" - {guest}" if guest else ""))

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
```

---

## Phase 5: 简易Web UI（Day 7-8）

```python
# app.py — 用Gradio快速出个可交互的界面
# pip install gradio

import gradio as gr
from scripts.query import load_index, generate_essay

index = load_index()

def answer(question: str):
    if not question.strip():
        return "请输入问题"
    return generate_essay(question, index)

demo = gr.Interface(
    fn=answer,
    inputs=gr.Textbox(label="你的问题", placeholder="例如：嘉宾们对AI的未来怎么看？"),
    outputs=gr.Markdown(label="作文式回答"),
    title="访谈问答机器人",
    description="基于600+访谈文档，生成有引用出处的作文式回答",
)

demo.launch()
```

---

## 执行节奏总结

| 阶段 | 天数 | 产出 | 关键验证点 |
|------|------|------|-----------|
| Phase 0 环境搭建 | Day 1 | 项目跑通 | 依赖安装OK |
| Phase 1 文档提取 | Day 2-3 | extracted.json | 抽查文本完整性 |
| Phase 2 智能分块 | Day 3-4 | chunks.json | 抽查chunk边界合理性 |
| Phase 3 建索引 | Day 4-5 | ChromaDB就绪 | 手动查几个query的检索结果 |
| Phase 4 问答生成 | Day 5-7 | 命令行可用 | **核心验证：作文质量+引用准确性** |
| Phase 5 Web UI | Day 7-8 | Gradio界面 | 可以让其他人试用 |

---

## 先从20个文档开始！

**不要一上来就处理600个文档。** 先挑20-30个有代表性的文档放到 `data/raw/`，跑通全流程。
重点验证：
1. 检索质量：问10个问题，看召回的片段是否相关
2. 作文质量：结构是否清晰、引用是否准确、是否有幻觉
3. 分块质量：chunk边界是否合理，有没有把完整讨论切碎

全部验证OK后，再扩到全量数据。

---

## 后续优化方向（验证通过后）

- **混合检索**: 加BM25关键词检索（用 `llama-index-retrievers-bm25`）
- **Reranker**: 加一个重排序模型提升检索精度（`BAAI/bge-reranker-v2-m3`）
- **Chunk摘要**: 为每个chunk生成摘要，用摘要做embedding
- **对话记忆**: 支持多轮追问
- **迁移到Supabase pgvector**: 如果要部署线上服务
