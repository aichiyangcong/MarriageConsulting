# scripts/02_chunk.py
"""
访谈文档智能分块脚本
支持两种格式：
  A. 多人对话（"真儿：xxx"）
  B. 独白/讲述（纯段落文本）
"""

import re
import json
from dataclasses import dataclass, asdict
from typing import List, Tuple

@dataclass
class Chunk:
    doc_filename: str       # 来源文件名
    doc_title: str          # 文档标题（从文件名/文档首行提取）
    series: str             # 系列名，如 "单亲家庭的挑战"
    episode: str            # 集数，如 "01"
    subtitle: str           # 子话题，如 "疲倦"
    speakers: List[str]     # 该chunk涉及的说话人
    chunk_id: str           # 唯一ID
    chunk_index: int        # 在文档内的序号
    text: str               # chunk内容
    format_type: str        # "dialogue" | "monologue"
    char_count: int         # 字符数


# ============================================================
# 1. 标题元数据解析
# ============================================================

def parse_title_metadata(title: str) -> dict:
    """
    从标题中提取结构化元数据
    
    示例标题格式：
      "单亲家庭的挑战(01)——疲倦"
      "婚姻中的沟通(03)——倾听的艺术"
      "圣诞特别行动(7)"
      "随便聊聊信仰"
    """
    result = {"series": "", "episode": "", "subtitle": ""}

    # 尝试匹配: 系列名(集数)——子话题
    m = re.match(r'^(.+?)\((\d+)\)\s*[——\-\–]+\s*(.+)$', title)
    if m:
        result["series"] = m.group(1).strip()
        result["episode"] = m.group(2).strip()
        result["subtitle"] = m.group(3).strip()
        return result

    # 尝试匹配: 系列名(集数)
    m = re.match(r'^(.+?)\((\d+)\)\s*$', title)
    if m:
        result["series"] = m.group(1).strip()
        result["episode"] = m.group(2).strip()
        return result

    # 无法解析，整个标题作为series
    result["series"] = title.strip()
    return result


# ============================================================
# 2. 格式检测
# ============================================================

# 说话人模式：2-5个中文字符 + 中文冒号/英文冒号
# 必须出现在行首（段落开头）
SPEAKER_PATTERN = re.compile(
    r'^([\u4e00-\u9fff]{1,5})[：:]'
)

def detect_format(text: str) -> str:
    """
    检测文本是对话格式还是独白格式
    规则：如果超过30%的段落以"说话人："开头，判定为对话
    """
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
    if not paragraphs:
        return "monologue"

    speaker_count = sum(1 for p in paragraphs if SPEAKER_PATTERN.match(p))
    ratio = speaker_count / len(paragraphs)

    return "dialogue" if ratio > 0.3 else "monologue"


# ============================================================
# 3. 对话格式切分
# ============================================================

def chunk_dialogue(text: str, min_chars=200, max_chars=1500) -> List[dict]:
    """
    对话格式：按说话人轮次切分
    
    策略：
    - 每次说话人切换是一个潜在的切分点
    - 把相邻的几轮对话合并成一个chunk（保持上下文连贯）
    - 控制每个chunk在 min_chars ~ max_chars 范围内
    """
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]

    # 第一步：识别每个"发言段"
    # 一个发言段 = 说话人标识 + 内容（可能跨多个自然段，直到下一个说话人出现）
    utterances = []  # [(speaker, text), ...]
    current_speaker = None
    current_text = ""

    for para in paragraphs:
        match = SPEAKER_PATTERN.match(para)
        if match:
            # 新的说话人出现
            if current_speaker is not None:
                utterances.append((current_speaker, current_text.strip()))
            current_speaker = match.group(1)
            # 去掉说话人前缀，保留内容
            content_start = match.end()
            current_text = para[content_start:].strip()
        else:
            # 同一个说话人的续接段落
            if current_speaker is not None:
                current_text += "\n" + para
            else:
                # 文档开头没有说话人标识的段落（可能是标题或引言）
                utterances.append(("__intro__", para))

    # 别忘了最后一段
    if current_speaker is not None:
        utterances.append((current_speaker, current_text.strip()))

    # 第二步：将多个发言段合并成chunk
    chunks = []
    current_chunk_parts = []
    current_chunk_speakers = set()
    current_len = 0

    for speaker, utt_text in utterances:
        formatted = f"{speaker}：{utt_text}" if speaker != "__intro__" else utt_text
        part_len = len(formatted)

        # 如果加入后超过max，先保存当前chunk
        if current_len + part_len > max_chars and current_len >= min_chars:
            chunks.append({
                "text": "\n\n".join(current_chunk_parts),
                "speakers": list(current_chunk_speakers - {"__intro__"}),
            })
            current_chunk_parts = []
            current_chunk_speakers = set()
            current_len = 0

        current_chunk_parts.append(formatted)
        current_chunk_speakers.add(speaker)
        current_len += part_len

    # 最后一个chunk
    if current_chunk_parts:
        chunks.append({
            "text": "\n\n".join(current_chunk_parts),
            "speakers": list(current_chunk_speakers - {"__intro__"}),
        })

    return chunks


# ============================================================
# 4. 独白格式切分
# ============================================================

def chunk_monologue(text: str, min_chars=200, max_chars=1500) -> List[dict]:
    """
    独白格式：按段落自然边界切分
    
    策略：
    - 以空行分隔的段落为基本单位
    - 将多个短段落合并到一个chunk
    - 长段落单独成chunk（超长的强制在句号处切分）
    """
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]

    chunks = []
    current_parts = []
    current_len = 0

    for para in paragraphs:
        para_len = len(para)

        # 如果单个段落就超长，在句号处切分
        if para_len > max_chars:
            # 先保存之前积累的
            if current_parts:
                chunks.append({
                    "text": "\n\n".join(current_parts),
                    "speakers": [],
                })
                current_parts = []
                current_len = 0

            # 按句号切分长段落
            sentences = re.split(r'(。|！|？)', para)
            sub_chunk = ""
            for i in range(0, len(sentences) - 1, 2):
                sentence = sentences[i] + (sentences[i + 1] if i + 1 < len(sentences) else "")
                if len(sub_chunk) + len(sentence) > max_chars and sub_chunk:
                    chunks.append({"text": sub_chunk.strip(), "speakers": []})
                    sub_chunk = sentence
                else:
                    sub_chunk += sentence
            if sub_chunk:
                chunks.append({"text": sub_chunk.strip(), "speakers": []})
            continue

        # 正常合并逻辑
        if current_len + para_len > max_chars and current_len >= min_chars:
            chunks.append({
                "text": "\n\n".join(current_parts),
                "speakers": [],
            })
            current_parts = []
            current_len = 0

        current_parts.append(para)
        current_len += para_len

    if current_parts:
        chunks.append({
            "text": "\n\n".join(current_parts),
            "speakers": [],
        })

    return chunks


# ============================================================
# 5. 主流程
# ============================================================

def process_all_docs(extracted_path: str, output_path: str):
    """处理所有文档，输出chunks"""
    with open(extracted_path, "r", encoding="utf-8") as f:
        docs = json.load(f)

    all_chunks = []
    stats = {"dialogue": 0, "monologue": 0, "total_chunks": 0}

    for doc in docs:
        text = doc["full_text"]
        title = doc["title"]

        # 解析标题元数据
        meta = parse_title_metadata(title)

        # 检测格式
        fmt = detect_format(text)
        stats[fmt] += 1

        # 切分
        if fmt == "dialogue":
            raw_chunks = chunk_dialogue(text)
        else:
            raw_chunks = chunk_monologue(text)

        # 组装最终chunk对象
        for i, rc in enumerate(raw_chunks):
            chunk = Chunk(
                doc_filename=doc["filename"],
                doc_title=title,
                series=meta["series"],
                episode=meta["episode"],
                subtitle=meta["subtitle"],
                speakers=rc["speakers"],
                chunk_id=f"{doc['filename']}__chunk_{i:03d}",
                chunk_index=i,
                text=rc["text"],
                format_type=fmt,
                char_count=len(rc["text"]),
            )
            all_chunks.append(asdict(chunk))

        stats["total_chunks"] += len(raw_chunks)

    # 保存
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)

    # 打印统计
    print(f"\n{'='*50}")
    print(f"处理完成!")
    print(f"  对话格式文档: {stats['dialogue']} 个")
    print(f"  独白格式文档: {stats['monologue']} 个")
    print(f"  共生成 chunks: {stats['total_chunks']} 个")
    print(f"  平均每文档: {stats['total_chunks'] / len(docs):.1f} 个chunks")

    # chunk长度分布
    lengths = [c["char_count"] for c in all_chunks]
    print(f"  chunk长度: 最短{min(lengths)}字, 最长{max(lengths)}字, 平均{sum(lengths)/len(lengths):.0f}字")
    print(f"{'='*50}")


if __name__ == "__main__":
    process_all_docs("./data/extracted.json", "./data/chunks.json")
