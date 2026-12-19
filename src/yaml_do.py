"""该文件————专门负责读取 semantic_config.yaml（读业务字典）"""

import os
import yaml

# 找到项目文件夹路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接路径
YAML_PATH = os.path.join(BASE_DIR, "semantic", "semantic_config.yaml")

# 封装读取 YAML 文件
# encoding="utf-8" 是为了防止中文（同义词、业务口径）出现乱码
def load_yaml_config() ->dict:
    """读取 YAML 文件并返回字典"""
    try:
        with open(YAML_PATH, "r", encoding="utf-8") as file:
            return yaml.safe_load(file)
            # safe_load：安全地把 yaml 翻译成 Python 数据结构，禁止执行危险代码
    except Exception as e:
        raise ValueError(f"读取语义层配置文件失败：{str(e)}")

def get_aiknow_yaml_text() ->str:
    """把 YAML 字典转换成大模型能看懂的格式化文字块
    对应3.1.2的{metrics_text} 和 {dimensions_text}，即 prompt的语义层元数据"""
    config = load_yaml_config()
    metrics = config.get('metrics', [])
    dimensions = config.get('dimensions', [])
    # get函数是字典的取值，语法：字典对象.get(键名,无该键返回的默认值)

    # 拼装【业务指标字典】文字
    metrics_text = "【业务指标字典】\n"
    for m in metrics:
        synonyms_str = "，".join(m.get("synonyms", []))
        # "，"作为分隔符，
        # synonyms_str是将同义词列表转换为让大模型能直接读懂用逗号隔开的干净字符串
        metrics_text += f"- 指标名：{m['name']} | 同义词：{synonyms_str} | " \
                        f"计算公式：{m['expr']} | 说明：{m['description']}\n"

    # 拼装【业务维度字典】文字
    dimensions_text = '\n【业务维度字典】\n'
    for m in dimensions:
        synonyms_str = "，".join(m.get('synonyms', []))
        dimensions_text += f"- 维度名：{m['name']} | 同义词：{synonyms_str} | " \
                           f"物理字段：{m['column']} | 说明：{m['description']}\n"

    # 返回合并好的metrics_text + dimensions_text
    return metrics_text + dimensions_text

# ================= 本地测试 ===================
if __name__ == "__main__":
    # 测试load_semantic_config函数输出内容
    # print(load_semantic_config())

    # 调用get_semantic_text()
    print(get_aiknow_yaml_text())