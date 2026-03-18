#!/usr/bin/env python
# test_system.py - 快速测试系统是否正常工作

import sys
sys.path.append('scripts')

def test_extraction():
    """测试文档提取"""
    import json
    try:
        with open('./data/extracted.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"✅ 文档提取: {len(data)} 个文档")
        return True
    except Exception as e:
        print(f"❌ 文档提取失败: {e}")
        return False

def test_chunking():
    """测试分块"""
    import json
    try:
        with open('./data/chunks.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"✅ 智能分块: {len(data)} 个chunks")
        return True
    except Exception as e:
        print(f"❌ 分块失败: {e}")
        return False

def test_index():
    """测试索引"""
    try:
        import chromadb
        from config import CHROMA_DB_PATH
        client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
        collection = client.get_collection("interviews")
        count = collection.count()
        print(f"✅ 向量索引: {count} 个向量")
        return True
    except Exception as e:
        print(f"❌ 索引测试失败: {e}")
        return False

def test_query():
    """测试查询"""
    try:
        from scripts.query import load_index, retrieve
        print("正在加载索引...")
        index = load_index()
        print("正在测试检索...")
        context, nodes = retrieve(index, "父母如何倾听孩子", top_k=3)
        print(f"✅ 查询测试: 检索到 {len(nodes)} 个相关片段")
        print(f"\n示例片段:\n{nodes[0].text[:200]}...")
        return True
    except Exception as e:
        print(f"❌ 查询测试失败: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("系统测试")
    print("=" * 60)

    results = []
    results.append(("文档提取", test_extraction()))
    results.append(("智能分块", test_chunking()))
    results.append(("向量索引", test_index()))
    results.append(("查询功能", test_query()))

    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    for name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{name}: {status}")

    all_passed = all(r[1] for r in results)
    if all_passed:
        print("\n🎉 所有测试通过！系统可以正常使用。")
    else:
        print("\n⚠️  部分测试失败，请检查错误信息。")
