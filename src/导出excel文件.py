import os
import duckdb

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "tpch.db")
con = duckdb.connect(DB_PATH)

# 要导出的表名列表
tables = ["orders", "customer", "lineitem"]

for table_name in tables:
    print(f"正在导出 {table_name} 表...")
    # 查询前 50 行
    df = con.sql(f"SELECT * FROM {table_name} LIMIT 50").df()
    # 拼接保存路径
    excel_path = os.path.join(BASE_DIR, "data", f"{table_name}_预览.xlsx")
    df.to_excel(excel_path, index=False)
    print(f"{table_name} 导出成功！路径：{excel_path}")

print("全部导出完毕！去 data 文件夹看吧。")