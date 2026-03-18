# scripts/02_chunk.py
import re
import json
from dataclasses import dataclass

@dataclass
class Chunk:
    doc_filename: str    # 来源文档
    doc_title: str       # 节目/文档标题
    channel: str         # 频道名称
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
    - "真儿：" / "程子道："
    """
    # 常见的说话人标识模式（中文名+冒号）
    speaker_pattern = re.compile(
        r'^([\u4e00-\u9fff]{2,4}[：:]|[A-Za-z]+[：:])',
        re.MULTILINE
    )

    # 按行分割
    lines = text.split('\n')
    chunks = []
    current_chunk = []
    current_length = 0

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # 检查是否是说话人开头
        is_speaker_line = speaker_pattern.match(line)

        # 如果当前chunk已经足够长，且遇到新的说话人，就切分
        if is_speaker_line and current_length >= min_chunk_len:
            if current_chunk:
                chunk_text = '\n'.join(current_chunk)
                chunks.append(chunk_text)
                current_chunk = []
                current_length = 0

        current_chunk.append(line)
        current_length += len(line)

        # 如果当前chunk太长，强制切分
        if current_length > max_chunk_len:
            chunk_text = '\n'.join(current_chunk)
            chunks.append(chunk_text)
            current_chunk = []
            current_length = 0

    # 处理最后一个chunk
    if current_chunk and current_length >= min_chunk_len:
        chunk_text = '\n'.join(current_chunk)
        chunks.append(chunk_text)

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
            current = " ".join(words[-overlap:]) + "\n" + para if overlap and len(words) > overlap else para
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
                channel=doc["channel"],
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
