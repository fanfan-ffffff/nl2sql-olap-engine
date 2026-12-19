"""该文件————专门负责检查SQL是否合法"""

import sqlglot
"""Python 的 SQL 处理库，
    把 SQL 字符串转成 AST 抽象语法树，方便程序看懂 SQL 结构"""
from sqlglot import exp
from db import get_conn

def safe_sql(sql: str) -> bool:
    """
    第一层安检门 + 模块C（安全拦截）
    1. 用 sqlglot 拦截危险操作（防删库）
    2. 用 EXPLAIN 预检语法和字段是否存在（防瞎编）
    """
    # 查看传进来的sql语句是否为空
    if not sql or not sql.strip():
        raise ValueError("SQL 语句为空")

    # 安检 1：模块C —— 安全拦截（用 sqlglot 查 AST）
    try:
        expression = sqlglot.parse_one(sql, read="duckdb")
        # parse_one：把一条SQL字符串，解析（parse）成一个语法树对象
    except Exception as e:
        raise ValueError(f"SQL 语法解析错误: {str(e)}")
    # 这里解析用try-except的原因：
    # 1、如果大模型抽风，生成的sql语句少括号 / 关键字写错 / 废话没删干净等等...可以果断捕捉
    # 2、如果sqlglot没有运行成功，程序不会崩溃，而是被except捕捉

    # 只要包含这些危险的节点，直接拦截
    dangerous_nodes = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter)
    # exp：expression的缩写，是 sqlglot 库中所有 SQL 抽象语法树（AST）节点类的集合。
    # exp.Insert：代表 INSERT 插入语句节点。
    for node in expression.walk():
        # expression.walk()：采用深度优先遍历（DFS）算法，遍历 AST 中的所有子节点。
        if isinstance(node, dangerous_nodes):
            raise ValueError(f"安全拦截（模块C）：系统禁止执行 {node.key.upper()} 操作！只能执行 SELECT 查询。")


    # 安检 2：第一层门 —— EXPLAIN 预检（查语法、字段）
    con = get_conn()
    try:
        # 如果大模型瞎编了字段，这里会瞬间抛错
        con.sql(f"EXPLAIN {sql}").fetchall()
        # fetchall：真正触发EXPLAIN语句，并把数据库返回的所有结果变成一个标准的 Python 列表
    except Exception as e:
        raise ValueError(f"数据库预检失败（语法错误或字段不存在）: {str(e)}")

    # 两关都过了，放行
    return True

if __name__ == '__main__':
    # sql = 'delete from customer where c_custkey = 10;'
    sql = 'select * from orders where orderkey < 10'
    safe_sql(sql)