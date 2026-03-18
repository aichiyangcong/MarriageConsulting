# scripts/01_extract.py
import os
import re
from docx import Document
from dataclasses import dataclass, asdict
import json

@dataclass
class InterviewDoc:
    filename: str
    channel: str         # 频道名称（文件夹名）
    title: str           # 从文件名或文档标题提取
    guest: str           # 嘉宾名（如果能从文件名/内容提取）
    date: str            # 日期（如果有）
    full_text: str       # 完整文本
    paragraphs: list     # 按段落切分的列表

def extract_docx(filepath: str, channel: str) -> InterviewDoc:
    """提取单个docx文件的文本和元数据"""
    doc = Document(filepath)
    filename = os.path.basename(filepath)

    # 提取所有段落文本
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    full_text = "\n".join(paragraphs)

    # 从文件名提取信息
    # 例如文件名格式: "PC21003-210226.docx"
    title = filename.replace(".docx", "")

    # 尝试从文件名提取日期（格式：YYMMDD）
    date_match = re.search(r'(\d{6})', filename)
    date = date_match.group(1) if date_match else ""

    # 嘉宾信息暂时留空，后续可以从文本内容中提取
    guest = ""

    return InterviewDoc(
        filename=filename,
        channel=channel,
        title=title,
        guest=guest,
        date=date,
        full_text=full_text,
        paragraphs=paragraphs,
    )

def batch_extract(docs_dir: str, output_path: str):
    """批量提取所有文档，保留频道层级"""
    results = []

    # 遍历频道文件夹
    for channel_folder in os.listdir(docs_dir):
        channel_path = os.path.join(docs_dir, channel_folder)

        # 跳过非目录和隐藏文件
        if not os.path.isdir(channel_path) or channel_folder.startswith('.'):
            continue

        # 清理频道名称（去掉-Final后缀）
        channel_name = channel_folder.replace('-Final', '')

        print(f"\n处理频道: {channel_name}")

        # 遍历该频道下的所有docx文件
        for fname in os.listdir(channel_path):
            if not fname.endswith(".docx") or fname.startswith("~$"):
                continue

            filepath = os.path.join(channel_path, fname)
            try:
                doc = extract_docx(filepath, channel_name)
                results.append(asdict(doc))
                print(f"  ✅ {fname}")
            except Exception as e:
                print(f"  ❌ {fname}: {e}")

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n共提取 {len(results)} 个文档")

if __name__ == "__main__":
    batch_extract("./data/raw", "./data/extracted.json")
