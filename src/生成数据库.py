import duckdb
import os
import time

# 1. 创建一个新的大数据库文件
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db_path = os.path.join(BASE_DIR, "data/tpch_large.db")
print(f"开始连接并生成数据库：{db_path}")
con = duckdb.connect(db_path)

# 2. 安装并加载 tpch 扩展
con.execute("INSTALL tpch;")
con.execute("LOAD tpch;")

# 3. 生成数据 (核心参数 sf)
# sf=0.1 大约 100MB (约 60万行明细)
# sf=1.0 大约 1GB (约 600万行明细)
start_time = time.time()
print("正在生成数据，请耐心等待...")
con.execute("CALL dbgen(sf=0.1);")
print(f"数据生成完成！耗时 {time.time() - start_time:.2f} 秒")

# 4. 验证一下生成了多少行
print("\n--- 数据量验证 ---")
con.sql("SELECT COUNT(*) AS lineitem_rows FROM lineitem;").show()
con.close()