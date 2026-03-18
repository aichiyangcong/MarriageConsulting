# app.py — 用Gradio快速出个可交互的界面
import gradio as gr
import sys
sys.path.append('scripts')
from scripts.query import load_index, generate_essay

print("正在加载索引...")
index = load_index()
print("索引加载完成！")

def answer(question: str):
    if not question.strip():
        return "请输入问题"
    try:
        return generate_essay(question, index)
    except Exception as e:
        return f"生成失败：{str(e)}"

demo = gr.Interface(
    fn=answer,
    inputs=gr.Textbox(
        label="你的问题",
        placeholder="例如：嘉宾们对亲子教育有什么看法？",
        lines=3
    ),
    outputs=gr.Markdown(label="作文式回答"),
    title="访谈问答机器人",
    description="基于婚姻辅导访谈文档，生成有引用出处的作文式回答",
    examples=[
        ["父母如何更好地倾听孩子？"],
        ["如何处理亲子关系中的冲突？"],
        ["父母在教育中容易犯哪些错误？"]
    ]
)

if __name__ == "__main__":
    demo.launch(share=False)
