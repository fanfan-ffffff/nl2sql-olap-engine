"""查询8个表格都有多少数据"""
import os
import duckdb

file_name = "tpch.db"
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", file_name)
con = duckdb.connect(DB_PATH)

tables = con.sql("SHOW TABLES").fetchall()

print(f"数据库名：{file_name}")
print("======TPC-H (SF=1) 各表数据量统计=====")
for table in tables:
    table_name = table[0]
    count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
    print(f"表名: {table_name:10} | 行数: {count:,} 条")

size_bytes = os.path.getsize(DB_PATH)
size_mb = size_bytes / (1024 * 1024)    # 换算成 MB
print(f"数据库文件大小是：{size_mb:.2f} MB")



