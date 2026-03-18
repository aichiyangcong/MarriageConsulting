# 访谈问答机器人

基于婚姻辅导访谈文档的RAG问答系统，可以生成有引用出处的作文式回答。

## 项目结构

```
.
├── config.py              # 配置文件
├── app.py                 # Gradio Web界面
├── data/
│   ├── raw/              # 原始docx文件（按频道组织）
│   ├── extracted.json    # 提取的文本数据
│   └── chunks.json       # 分块后的数据
├── scripts/
│   ├── 01_extract.py     # 文档提取脚本
│   ├── 02_chunk.py       # 智能分块脚本
│   ├── 03_index.py       # 建立向量索引
│   └── 04_query.py       # 问答查询脚本
└── chroma_db/            # ChromaDB向量数据库
```

## 使用步骤

### 1. 环境已搭建完成

虚拟环境和依赖已安装。激活环境：
```bash
source .venv/bin/activate
```

### 2. 数据处理流程

已完成的步骤：
- ✅ 文档提取：19个文档已提取
- ✅ 智能分块：200个chunks已生成
- 🔄 索引构建：正在进行中...

### 3. 使用命令行问答

索引构建完成后，运行：
```bash
python scripts/04_query.py
```

### 4. 使用Web界面

需要先安装gradio：
```bash
pip install gradio
```

然后运行：
```bash
python app.py
```

## 配置说明

在 `config.py` 中可以调整：
- `EMBEDDING_MODEL`: 中文embedding模型
- `LLM_MODEL`: Claude模型选择
- `TOP_K`: 检索返回的片段数量
- `CHUNK_SIZE`: 分块大小

## 数据来源

当前包含4个频道的访谈数据：
- 家长学堂
- 单亲部落
- 我家会客厅
- 真爱世界

共19个访谈文档，200个文本块。

## 注意事项

1. 确保设置了 `ANTHROPIC_API_KEY` 环境变量
2. 首次运行会下载中文embedding模型（约1GB）
3. 索引构建需要几分钟时间
