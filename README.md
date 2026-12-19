# 基于大模型的 OLAP 数据分析引擎定制与研发

基于 **Streamlit + 本地 Ollama(Qwen2.5-7B) + DuckDB + YAML 语义层** 的自然语言 OLAP 数据分析系统。用户输入自然语言问题，系统自动完成 Prompt 组装、大模型生成 SQL、AST 安全拦截、DuckDB EXPLAIN 字段预检、只读执行查询，并在前端展示 SQL、数据结果、自动图表和最近 20 条历史记录。

---

## 1. 业务背景与目标

### 业务痛点
- 业务人员不会手写 SQL，取数依赖开发人员；
- “销售额 / GMV / 客单价 / 退货量 / 净销售额”等指标口径不统一；
- 直接把大模型生成的 SQL 丢给数据库，存在删库、字段幻觉、数据隐私泄露风险。

### 项目目标
- 用 YAML 语义层统一业务指标与维度口径；
- 本地部署大模型生成 SQL，业务数据不出本机；
- 使用 `sqlglot` AST 拦截危险操作，使用 DuckDB `EXPLAIN` 预检字段是否存在；
- SQL 报错时自动把错误信息打回大模型重写，最多重试 2 次；
- 前端支持明细脱敏展示、历史查询持久化、自动选择图表。

---

## 2. 系统整体架构与执行流程

1. 用户在前端输入自然语言问题；
2. `src/ai.py` 调用 `src/db.py` 获取物理表结构，调用 `src/yaml_do.py` 获取 YAML 语义字典，组装 Prompt；
3. 通过 OpenAI 兼容接口调用本地 Ollama（默认示例端口 `11451`，模型 `qwen2.5:7b`）；
4. `src/safe.py` 执行双层校验：
   - 逻辑层：`sqlglot` 解析 AST，拦截 `INSERT/UPDATE/DELETE/DROP/CREATE/ALTER` 等危险操作；
   - 物理层：DuckDB `EXPLAIN` 预检表名和字段是否存在，不真正扫描业务数据；
5. `src/db.py` 以只读模式在 DuckDB 中执行 SQL，返回 Pandas DataFrame；
6. 若任一环节报错，`src/main_run.py` 捕获错误并拼接反馈，打回大模型重写，最多重试 2 次；
7. `app.py` 展示 SQL、耗时、查询结果、自动图表，并写入最近 20 条本地历史记录。

---

## 3. 核心模块与文件职责

| 文件 / 目录 | 职责 |
|---|---|
| `app.py` | Streamlit 前端：三个同级视图（大模型分析 / 历史记录 / 业务指标字典）、脱敏模式、自动图表、后台线程查询、历史记忆展示 |
| `src/ai.py` | 组装 Prompt（角色规则 + YAML 语义层 + 表结构 + 输出规范），调用 Ollama，提取纯净 SQL |
| `src/db.py` | DuckDB 单例只读连接、执行 SQL、获取表结构、获取 EXPLAIN 执行计划 |
| `src/safe.py` | 模块 C 安全拦截（AST 深度遍历）+ EXPLAIN 字段预检 |
| `src/main_run.py` | 核心调度：生成 SQL -> 安全校验 -> 执行 -> 异常捕获与自反思重试（最多 2 次） |
| `src/yaml_do.py` | 读取 YAML 语义配置并转换成 Prompt 文字块 |
| `semantic/semantic_config.yaml` | YAML 语义层：业务指标字典 + 业务维度字典 |
| `src/生成数据库.py` | 本地生成 TPC-H 数据库（辅助脚本） |
| `src/测试.py` | 本地测试、统计表行数（辅助脚本） |
| `src/导出excel文件.py` | 导出评测结果 Excel（辅助脚本） |

---

## 4. 技术栈

- 前端：Streamlit、Altair
- 大模型：本地 Ollama + Qwen2.5-7B（OpenAI 兼容 SDK）
- OLAP 引擎：DuckDB
- 数据处理：Pandas
- SQL 安全与解析：sqlglot
- 语义层：YAML
- 持久化：本地 JSON（最近 20 条历史记录）
- 并发：Python `threading` 后台查询，切换历史视图不中断分析

---

## 5. 数据说明

- 数据集：TPC-H SF=1
- 数据库文件：`data/tpch.db`（约 267.26 MB，已加入 `.gitignore`，不提交仓库）
- 主要表行数：

| 表名 | 行数 |
|---|---:|
| customer | 150,000 |
| lineitem | 6,001,215 |
| nation | 25 |
| orders | 1,500,000 |
| part | 200,000 |
| partsupp | 800,000 |
| region | 5 |
| supplier | 10,000 |

> 本地可通过 `src/生成数据库.py` 重新生成数据库。

---

## 6. 前端功能说明

- **大模型分析**：输入问题 -> 按钮触发后台查询 -> 转圈加载 -> 展示 SQL、耗时、结果表格、自动图表、EXPLAIN 执行计划；
- **历史记录**：侧边栏最多保存最近 20 条查询，点选查看详情（问题、耗时、尝试次数、返回行数、状态、SQL、表格、图表）；
- **业务指标字典**：卡片式展示 YAML 中的业务指标与业务维度；
- **明细脱敏模式**：开启后只展示表头结构和数值列统计摘要，隐藏明细行；
- **自动图表**：单行结果用指标卡、时间维度用折线图、分类维度用柱状图、占比语义且类别少时用环形图。

---

## 7. 安全与隐私说明

- 大模型仅接收表结构与 YAML 语义元数据，不接收真实业务行数据；
- DuckDB 连接使用 `read_only=True`；
- `sqlglot` AST 拦截危险 SQL 操作；
- `EXPLAIN` 预检不消耗真实扫描算力；
- 历史记录只保存在本地 `query_history.json`，最多 20 条；
- 前端提供明细脱敏开关。

---

## 8. 测试与评测

- 设计 63 道测试题，覆盖 8 类：
  - 基础聚合
  - 分组排序
  - 时间过滤
  - 复杂关联
  - 多维分析（窗口函数/累计/同比）
  - 高阶查询（CTE / 多表 JOIN）
  - TPC-H 标准查询
  - 鲁棒性测试
- 测试结果包括：SQL 语法正确率、执行准确率、重试修复率、查询耗时等。

---

## 9. 运行方式

### 1. 安装依赖
```bash
pip install -r requirements.txt