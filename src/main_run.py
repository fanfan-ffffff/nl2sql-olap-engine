"""该文件————负责把所有py文件串联起来的核心主流程"""


from ai import generate_sql
from safe import safe_sql
from db import run_sql


def run_main(user_question: str) -> dict:
    """
    核心流程：接收问题——生成 SQL——校验——执行——返回结果
    最多重试2次
    """
    max_trytime = 2  # 最多允许重试2次（加上初始的1次，一共3次）
    try_time = 0  # 已尝试次数

    original_question = user_question
    # 备份最初的问题，作用：每次重试时重新组装Prompt
    last_sql = None  # 记录上一次生成的 SQL，方便报错时返回

    while try_time <= max_trytime:
        try:
            # Step 1：生成 SQL (调用 ai.py)
            print(f"\n（尝试第 {try_time + 1}/{max_trytime + 1} 次） 开始生成 SQL")
            current_sql = generate_sql(user_question)   # 当前generate_sql生成的最新sql
            # 注意：如果是重试，传入的 user_question 已经包含了错误反馈
            last_sql = current_sql
            # last_sql 的存在，是为了保证在任何灾难发生时，系统手里至少保留着最后一次成功生成的记录
            print(f"\n生成的 SQL:\n{current_sql}")

            # Step 2：安全检查与预检 (调用 safe.py)
            print("\n正在进行安全与语法校验......")
            safe_sql(current_sql)
            print("\n校验通过！")

            # Step 3：真正执行 (调用 db.py)
            print("\n正在连接 DuckDB 执行查询......")
            df = run_sql(current_sql)
            # 执行sql语句返回的pandas表格对象

            # 如果顺利走到这里，说明大功告成！
            print("\n查询成功！")
            return {
                "success": True,
                "sql": current_sql,
                "dataframe": df,
                "error": None,
                "try_time": try_time + 1
            }

        except Exception as e:
            # Step 4：捕获异常与自反思重写
            try_time += 1
            error_reason = str(e)
            print(f"\n❌ 第 {try_time} 次尝试失败，原因: {error_reason}")

            # 如果重试次数用光了，彻底结束
            if try_time > max_trytime:
                print("\n！！！重试次数已用完，系统终止。")
                return {
                    "success": False,
                    "sql": last_sql,
                    "dataframe": None,
                    "error": f"系统多次尝试后依然失败。最后一次错误: {error_reason}",
                    "try_time": try_time
                }
            else:
                print(f"！！！准备打回大模型重写（剩余机会：{max_trytime - try_time + 1} 次）...")

                # 核心亮点：把错误信息拼接到原问题后面，让大模型下次避开这个坑（前提：还有尝试次数）
                user_question = (
                    f"{original_question}\n\n"
                    f"！！！注意：你上次生成的 SQL 是：\n{last_sql}\n"
                    f"在执行时报错了，错误信息是：\n{error_reason}\n"
                    f"请仔细检查报错原因（比如字段名拼错、语法错误或业务逻辑不符），重新生成正确的 SQL。"
                )


# ============ 本地测试 ==============
if __name__ == "__main__":
    # 测试问题
    test_question = "帮我查一下所有订单的总销售额"
    print(f"用户问题：{test_question}")

    # 运行主流程
    result = run_main(test_question)

    # 打印最终结果
    print("\n====== 最终结果 ======")
    if result["success"]:
        print(f"成功执行！共尝试了 {result['try_time']} 次。")
        print("\n生成的 SQL:")
        print(result["sql"])
        print("\n查询结果表格 (DataFrame):")
        print(result["dataframe"])
    else:
        print("❌ 运行失败：")
        print(result["error"])