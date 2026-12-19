"""该文件————专门负责找 DuckDB数据库要数据"""

import os
import duckdb
import pandas as pd
"""pandas在这里就是duckdb和streamlit之间的中介"""

# 获取项目根目录，定位 db 文件
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
"""
    __file__：当前文件
    os.path.abspath()：拿到绝对路径，即D:\sf_python\...\src\db.py
    os.path.dirname()：拿到所在文件夹路径
"""
DB_PATH = os.path.join(BASE_DIR, "data", "tpch.db")

_con = None
# 为了配合if _con is None，使数据库始终只被打开一次

def get_conn():
    """单例只读连接（后续所有文件都靠他连接数据库）"""
    global _con
    if _con is None:
        # read_only=True 开启只读模式，防止大模型乱删数据
        _con = duckdb.connect(DB_PATH, read_only=True)
    return _con

def run_sql(sql: str) -> pd.DataFrame:
    """执行 SQL 并返回 Pandas DataFrame"""
    # 该函数只接收字符串（str）作为输入，并且结束后一定会返回一个 Pandas 表格（pd.DataFrame）
    con = get_conn()
    try:
        return con.sql(sql).df()
        # sql()：惰性执行，检查是否存在语法错误、对象/字段不存在等情况，若报错，df不会被唤醒
        # df()：DuckDB 提供的快捷转换函数，直接把结果转换成pandas表格
    except Exception as e:
        raise ValueError(f"SQL执行报错: {str(e)}")

def get_table_schema(table_name: str) -> str:
    """获取表结构，用于喂给大模型，对应3.1.2-2-c，system_prompt的一部分"""
    con = get_conn()
    try:
        df = con.sql(f"DESCRIBE {table_name}").df()
        # 拿到介绍表格内容的表格
        # DESCRIBE：介绍表格，有几列，每一列叫什么，是什么类型
        schema_text = f"表 {table_name} 结构：\n"
        for _, data in df.iterrows():
            # 调用iterrows会返回两个东西：索引（行号）、这一行的数据
            # _ 代表行号（不需要行号，所以用下划线占位），data 代表这一行的数据
            schema_text += f"- {data['column_name']} ({data['column_type']})\n"
        return schema_text
    except Exception as e:
        return f"获取表结构失败: {str(e)}"

def get_explain(sql: str) -> str:
    """获取执行计划（为后续的 EXPLAIN 优化预留），模块B的基础
    作用：
    1. 抓出全表扫描（SEQ_SCAN）
    2. 抓出笛卡尔积（CROSS_PRODUCT）
    3. 抓出过大的扫描行数（Rows）
    4. 提供“铁证”（最关键的一点）
    5. 为你的“阶段 6（评测）”提供数据
    """
    con = get_conn()
    try:
        res = con.sql(f"EXPLAIN {sql}").fetchall()
        # fetchall：真正触发explain语句，并把数据库返回的所有结果变成一个标准的 Python 列表
        return "\n".join([str(r[1]) for r in res])
        # 把每一段执行计划文本抽出来，合并成一整段纯文本字符串，以便做字符串匹配。
    except Exception as e:
        raise ValueError(f"获取执行计划失败: {str(e)}")


# ==================本地测试区====================
if __name__ == "__main__":
    print("=== 测试 1：执行 SQL 查数据 ===")
    try:
        df = run_sql("SELECT * FROM orders LIMIT 5")
        print(df)
    except Exception as e:
        print("查询失败：", e)

    print("\n=== 测试 2：获取表结构 ===")
    print(get_table_schema("orders"))

    print("\n=== 测试 3：查看执行计划（测试模块B预演） ===")
    plan = get_explain("SELECT * FROM orders")
    # 在终端里找一下，肯定能看到 SEQ_SCAN 这个词
    print(plan[:300] + "\n...(省略后续)")

    help(get_explain)

