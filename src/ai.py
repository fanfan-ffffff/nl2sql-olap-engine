"""该文件————专门负责调用大模型"""

import os
os.environ['NO_PROXY'] = 'localhost,127.0.0.1,::1'
"""告诉 Python，在访问本地地址时，千万别走电脑上的代理（VPN / 翻墙软件）"""

import re
import httpx
from openai import OpenAI

from db import get_table_schema
from yaml_do import get_aiknow_yaml_text

http_client = httpx.Client(trust_env=False)
"""完全让底层的网络请求库不读取系统的代理环境变量。"""

client = OpenAI(
    base_url="http://127.0.0.1:11451/v1",
    api_key="ollama",
    http_client=http_client    # 把我们自定义的、不走代理的客户端传进去
)

def ask_ai(system_prompt: str, user_question: str) ->str:
    """负责真正发请求给大模型，返回原始文本"""
    try:
        resp = client.chat.completions.create(
            # chat：代表对话类接口（区别于向量、图片等别的接口）
            # completions：补全 / 生成接口，chat completions 就是对话生成
            # .create()：发起一次请求，让模型生成回复
            model="qwen2.5:7b",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_question},
            ],
            temperature=0.1,
        )
        return resp.choices[0].message.content
        # 返回大模型回答的第一个答案的文本内容
    except Exception as e:
        raise ValueError(f"调用大模型API失败{str(e)}")

def extract_sql(text: str) ->str:
    """拿到ask_ai返回的答案，提取sql语句
    extract_sql：提取sql的意思  """
    match = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    # ?:————不捕获，只用来匹配
    # A?————A可有有无，所以就是(?:sql)可有可无
    # \s*————匹配 0 个或多个空格/换行符。不管大模型加没加换行，加了多少个空格，都能完美跳过。
    # .————任何字符
    # .*————前面的.可以重复很多次
    # *?————搭配起来就是非贪婪模式，遇到后面的```就停止
    # re.DOTALL————因为在默认情况.不能匹配换行，而re.DOTALL就是为了让.能匹配换行
    # re.IGNORECASE————忽略大小写
    if match:
        return match.group(1).strip()
        # .group(1)：取出第 1 个捕获组的内容，也就是 `(.*?)` 抓到的 SQL 文本
        # .strip()：字符串方法，删掉文字开头、结尾所有空格、换行、空白，中间内容不动

    # 兜底处理：如果大模型没按格式输出，直接去掉头尾的 ``` 符号
    return text.replace("```sql", "").replace("```", "").strip()

def generate_sql(user_question:str) ->str:
    """组装 Prompt 并提供最终接口，生成sql
    组装语义和表结构 —— 呼叫 AI —— 提取纯净 SQL"""

    table_name = ["customer", "lineitem",  "orders"]
    schema_text = ""
    for r in table_name:
        schema_text += get_table_schema(r) + "\n"
    semantic_text = get_aiknow_yaml_text()

    system_prompt = f"""
        # a.角色与总规则
        你是一个资深的DuckDB数据分析专家。你的任务是根据用户问题生成精准的SQL。
        严禁凭空捏造字段，必须严格使用下面提供的指标和表结构。
        
        # b.语义层元数据
        {semantic_text}
        
        # c.底层物理表结构
        {schema_text}
        
        # d.输出强制规范
        【输出规则】
        1.只能输出SQL代码，必须用```sql和```包裹。
        2.不要输出任何解释性的废话。
        3.只能写SELECT，禁止写DELETE/UPDATE/DROP 等修改数据的语句。
    """

    # 呼叫大模型
    askai = ask_ai(system_prompt, user_question)

    # 提取纯SQL返回
    clean_sql = extract_sql(askai)
    return clean_sql

def rewrite_sql(original_sql: str, explain_text: str, user_question: str) -> str:
    """模块B：根据 EXPLAIN 执行计划反馈，让大模型重写优化 SQL"""
    system_prompt = f"""
    # 角色与总规则
    你是一个资深的 DuckDB 性能优化专家。请根据执行计划反馈重写 SQL，在保证查询结果等价的前提下减少扫描范围、避免笛卡尔积、优化 JOIN 与过滤顺序。

    # 用户原始问题
    {user_question}

    # 原始 SQL
    {original_sql}

    # DuckDB EXPLAIN 执行计划（包含低效信号）
    {explain_text}

    # 输出强制规范
    1. 只能输出一条 SELECT 查询，必须用 ```sql 和 ``` 包裹。
    2. 不要输出任何解释性废话。
    3. 优先使用 WHERE 提前过滤、只 SELECT 必要列、避免 CROSS JOIN、合理使用 JOIN ON。
    4. 禁止写 INSERT/UPDATE/DELETE/DROP/CREATE/ALTER。
    """

    raw = ask_ai(system_prompt, "请重写优化 SQL")
    return extract_sql(raw)

# ============ 本地测试 ==============
if __name__ == "__main__":
    user_question = "帮我查一下所有订单的总销售额"
    print(f"用户问题：{user_question}")
    try:
        result_sql = generate_sql(user_question)
        print("生成干净的sql语句：")
        print(result_sql)
    except Exception as e:
        raise ValueError(f"测试失败：{str(e)}")
