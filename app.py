import sys
import os
import json
import time
import threading
import html

import pandas as pd
import streamlit as st

try:
    import altair as alt
except Exception:
    alt = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(BASE_DIR, "src"))

from src.main_run import run_main
from src.yaml_do import get_aiknow_yaml_text, load_yaml_config

HISTORY_FILE = os.path.join(BASE_DIR, "query_history.json")


# ============== 模块D：历史记忆 ==============
def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []
    return []


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-20:], f, ensure_ascii=False, indent=2)


def make_history_entry(question, result, used_time):
    df_hist = result.get("dataframe")
    preview_records, columns = [], []
    if df_hist is not None and not df_hist.empty:
        columns = [str(c) for c in df_hist.columns]
        sub = df_hist.head(30).copy()
        for c in sub.columns:
            if pd.api.types.is_datetime64_any_dtype(sub[c]):
                sub[c] = sub[c].astype(str)
        preview_records = json.loads(sub.to_json(orient="records", force_ascii=False))
    return {
        "question": question,
        "sql": result.get("sql", ""),
        "time": used_time,
        "success": bool(result.get("success")),
        "error": result.get("error"),
        "try_time": result.get("try_time", 1),
        "row_count": 0 if df_hist is None else len(df_hist),
        "columns": columns,
        "preview_records": preview_records,
    }


def _background_query(task, user_question):
    try:
        start_time = time.time()
        result = run_main(user_question)
        used_time = round(time.time() - start_time, 2)
    except Exception as e:
        used_time = 0
        result = {
            "success": False,
            "sql": "",
            "dataframe": None,
            "error": str(e),
            "try_time": 0,
        }

    task["result"] = result
    task["used_time"] = used_time
    task["done"] = True
    task["running"] = False

    try:
        hist = load_history()
        hist.append(make_history_entry(task["question"], result, used_time))
        save_history(hist)
        task["history_saved"] = True
    except Exception as e:
        task["history_save_error"] = str(e)


# ============== 展示辅助函数 ==============
def mask_dataframe_for_privacy(df):
    if df is None or df.empty:
        return df
    return df.head(0)


def build_numeric_summary(df):
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if not num_cols:
        return pd.DataFrame()
    desc = df[num_cols].agg(["count", "sum", "mean", "min", "max"]).T.reset_index()
    desc.columns = ["字段", "非空行数", "合计", "均值", "最小值", "最大值"]
    return desc


def auto_render_chart(df, question=""):
    if df is None or df.empty:
        st.info("查询结果为空，无法绘图。")
        return

    df_plot = df.copy()
    num_cols = [c for c in df_plot.columns if pd.api.types.is_numeric_dtype(df_plot[c])]
    time_keywords = ["date", "time", "year", "month", "quarter", "day", "week", "日期", "时间", "年", "月", "季", "周"]

    time_cols = []
    for c in df_plot.columns:
        low = str(c).lower()
        if any(k in low for k in time_keywords) or pd.api.types.is_datetime64_any_dtype(df_plot[c]):
            time_cols.append(c)

    cat_cols = [c for c in df_plot.columns if c not in num_cols and c not in time_cols]
    id_like_numeric = [
        c for c in num_cols
        if any(k in str(c).lower() for k in ["key", "id", "code", "no", "编号", "号"])
    ]

    # 情况1：单行 → 指标卡
    if len(df_plot) == 1 and len(num_cols) >= 1:
        st.markdown("#### 关键指标结果")
        metric_cols = st.columns(min(len(num_cols), 4))
        for i, c in enumerate(num_cols[:4]):
            val = df_plot.iloc[0][c]
            try:
                val_display = f"{val:,.2f}" if isinstance(val, float) else f"{val:,}"
            except Exception:
                val_display = str(val)
            metric_cols[i % len(metric_cols)].metric(label=str(c), value=val_display)
        st.caption("图表选择：单行汇总结果，使用指标卡展示，比画图更直观。")
        return

    # 情况2：时间序列 → 折线图
    if time_cols and num_cols:
        t_col, y_col = time_cols[0], num_cols[0]
        chart_df = df_plot[[t_col, y_col]].dropna().copy()
        try:
            chart_df = chart_df.sort_values(by=t_col)
        except Exception:
            pass
        if len(chart_df) > 200:
            chart_df = chart_df.head(200)
        chart_df = chart_df.set_index(t_col)
        st.line_chart(chart_df[y_col])
        st.caption(
            f"图表选择：检测到时间维度「{t_col}」与数值指标「{y_col}」，"
            "使用折线图展示趋势/同比/累计变化。"
        )
        return

    # 情况3：分类/维度 + 数值
    x_col = None
    if cat_cols:
        x_col = cat_cols[0]
    elif id_like_numeric and len(num_cols) >= 2:
        x_col = id_like_numeric[0]
    elif len(df_plot.columns) >= 2 and num_cols:
        x_col = df_plot.columns[0]

    y_col = None
    if num_cols:
        candidates = [c for c in num_cols if c != x_col]
        y_col = candidates[0] if candidates else num_cols[0]

    share_keywords = ["占比", "比例", "份额", "构成", "percent", "ratio", "share"]
    is_share_semantic = any(k in (question or "").lower() for k in share_keywords)

    if x_col and y_col:
        chart_df = df_plot[[x_col, y_col]].dropna().copy()
        if len(chart_df) > 20:
            chart_df = chart_df.sort_values(by=y_col, ascending=False).head(20)
            st.caption("结果类别较多，图表仅展示前 20 项，完整结果见上方表格。")

        if (
            alt is not None
            and len(chart_df) <= 10
            and is_share_semantic
            and (chart_df[y_col] >= 0).all()
        ):
            base = alt.Chart(chart_df).encode(
                theta=alt.Theta(field=y_col, type="quantitative"),
                color=alt.Color(field=x_col, type="nominal"),
                tooltip=[x_col, y_col],
            )
            st.altair_chart(base.mark_arc(innerRadius=60), use_container_width=True)
            st.caption(
                f"图表选择：检测到占比/构成语义且类别较少，使用环形图展示「{x_col}」对「{y_col}」的构成。"
            )
            return

        if len(chart_df) > 20:
            chart_df = chart_df.sort_values(by=y_col, ascending=False).head(20)
        chart_df = chart_df.set_index(x_col)
        st.bar_chart(chart_df[[y_col]])
        st.caption(
            f"图表选择：检测到分类维度「{x_col}」与数值指标「{y_col}」，"
            "使用柱状图展示对比/排名。"
        )
        return

    st.info("当前结果结构不适合自动绘图，请直接查看上方数据表格。")


def _sidebar_common(title):
    st.header(title)

    raw_hist = load_history()

    if st.button("🧹 清空历史记录"):
        if not raw_hist:
            st.info("暂无历史记录，无需清空。")
        else:
            st.session_state.show_clear_dialog = True
            st.rerun()

    only_success = st.checkbox("仅显示成功记录", value=True)
    records = raw_hist[-20:]
    if only_success:
        records = [r for r in records if r.get("success")]
    return records


# ============== 页面配置与状态 ==============
st.set_page_config(
    page_title="智能 OLAP 数据分析引擎",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="expanded",
)

defaults = {
    "query_history": load_history(),
    "current_result": None,
    "current_question": "",
    "current_time": None,
    "selected_history": None,
    "current_view": "analysis",
    "top_view_switch": "⌛ 大模型分析",
    "active_task": None,
    "sync_switch_to_analysis": False,
    "sync_switch_to_history": False,
    "show_clear_dialog": False,
}
for k, v in defaults.items():
    st.session_state.setdefault(k, v)

@st.dialog("确认清空历史记录")
def confirm_clear_dialog():


    st.write("确定要清空所有历史查询记录吗？此操作不可恢复。")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("确定清空", use_container_width=True, type="primary"):
            save_history([])
            st.session_state.query_history = []
            st.session_state.selected_history = None
            st.session_state.current_view = "analysis"
            st.session_state.sync_switch_to_analysis = True
            st.session_state.show_clear_dialog = False
            st.rerun()
    with c2:
        if st.button("取消", use_container_width=True):
            st.session_state.show_clear_dialog = False
            st.rerun()


if st.session_state.get("show_clear_dialog", False):
    confirm_clear_dialog()

# 同步顶部切换按钮状态（必须在 radio 创建前改）
if st.session_state.get("sync_switch_to_analysis", False):
    st.session_state.top_view_switch = "⌛ 大模型分析"
    st.session_state.sync_switch_to_analysis = False

if st.session_state.get("sync_switch_to_history", False):
    st.session_state.top_view_switch = "🕘 历史记录"
    st.session_state.sync_switch_to_history = False

nav_col, privacy_col = st.columns([1, 1])


def _on_top_switch_change():
    val = st.session_state.top_view_switch
    if "历史" in val:
        st.session_state.current_view = "history"
    elif "指标" in val or "字典" in val:
        st.session_state.current_view = "dictionary"
    else:
        st.session_state.current_view = "analysis"


with nav_col:
    st.radio(
        "视图切换",
        ["⌛ 大模型分析", "🕘 历史记录", "📖 业务指标字典"],
        horizontal=True,
        label_visibility="collapsed",
        key="top_view_switch",
        on_change=_on_top_switch_change,
    )

with privacy_col:
    privacy_mode = st.checkbox(
        "🔒 开启明细脱敏模式（隐藏明细数据，仅展示表头结构与数值摘要）",
        value=False,
    )


# ============== 主区域：大模型分析 ==============
if st.session_state.current_view == "analysis":
    st.title("📊 基于大模型的 OLAP 数据分析引擎")
    st.caption(
        "Streamlit + 本地 Ollama(Qwen2.5-7B) + DuckDB | "
        "YAML 语义层 + AST/EXPLAIN 安全防幻觉 + 自反思重写 + EXPLAIN 优化"
    )

    examples = [
        "帮我查一下所有订单的总销售额",
        "统计每个国家的订单销售总额，按销售总额降序",
        "查询1995年每个月订单总金额，以及和去年同月相比的同比金额",
        "找出每年订单金额前3的客户，输出年份、客户编号、总金额。",
        "查询下单和发货在同一天（l_shipdate = l_commitdate）的明细行数量。",
    ]
    choice = st.selectbox("💡 示例问题（可直接选择演示）", ["自定义"] + examples)
    user_question = st.text_input(
        "请输入您的分析问题：",
        value="" if choice == "自定义" else choice,
        placeholder="例如：帮我查一下所有订单的总销售额",
    )

    if st.button("开始分析 ⌛"):
        if not user_question.strip():
            st.warning("⚠️请先输入问题！")
        else:
            active = st.session_state.get("active_task")
            if active and active.get("running"):
                st.warning("⚠️当前已有分析正在后台运行，请稍候，或切到历史记录查看之前的查询。")
            else:
                task = {
                    "question": user_question,
                    "running": True,
                    "done": False,
                    "result": None,
                    "used_time": None,
                    "history_saved": False,
                }
                st.session_state.current_result = None
                st.session_state.current_question = ""
                st.session_state.current_time = None
                st.session_state.active_task = task
                threading.Thread(
                    target=_background_query, args=(task, user_question), daemon=True
                ).start()
                st.rerun()

    task = st.session_state.get("active_task")
    if task and task.get("done") and not task.get("applied"):
        st.session_state.current_result = task.get("result")
        st.session_state.current_question = task.get("question", "")
        st.session_state.current_time = task.get("used_time")
        task["applied"] = True
        st.session_state.active_task = task

    if task and task.get("running"):
        st.session_state.current_result = None
        st.markdown("""
        <style>
        @keyframes custom-spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }
        .custom-spinner-box {
            display: inline-flex;
            align-items: center;
            margin-top: 8px;
            padding: 8px 14px;
            background: #f6f8fa;
            border-radius: 8px;
            border: 1px solid #e5e7eb;
        }
        .custom-spinner {
            width: 18px;
            height: 18px;
            border: 3px solid #d0d7de;
            border-top: 3px solid #ff4b4b;
            border-radius: 50%;
            animation: custom-spin 0.8s linear infinite;
            margin-right: 10px;
        }
        .custom-spinner-text {
            color: #333;
            font-size: 15px;
            font-weight: 500;
        }
        </style>
        <div class="custom-spinner-box">
            <div class="custom-spinner"></div>
            <div class="custom-spinner-text">AI 正在分析并查询数据中，请稍候...</div>
        </div>
        """, unsafe_allow_html=True)
        time.sleep(0.4)
        st.rerun()

    result = st.session_state.current_result
    used_time = st.session_state.current_time
    current_question = st.session_state.current_question

    if result is not None:
        st.markdown("---")
        if result.get("success"):
            st.success(f"✅ 分析成功！耗时 {used_time} 秒（共尝试 {result['try_time']} 次）")
            st.subheader("💻 生成的 SQL")
            st.code(result.get("sql", ""), language="sql")

            if result.get("optimized_sql"):
                st.markdown("### ⚡ EXPLAIN 反馈重写优化对比")
                c1, c2 = st.columns(2)
                with c1:
                    st.markdown("**优化前 SQL / 耗时**")
                    st.code(result.get("original_sql", result.get("sql", "")), language="sql")
                    st.write(f"耗时：{result.get('original_time', used_time)} 秒")
                with c2:
                    st.markdown("**优化后 SQL / 耗时**")
                    st.code(result.get("optimized_sql", ""), language="sql")
                    st.write(f"耗时：{result.get('optimized_time', 'N/A')} 秒")
                st.info("执行计划命中 SEQ_SCAN / CROSS_PRODUCT，已触发大模型重写。")

            st.markdown("---")
            st.subheader("📊 查询结果")
            df = result.get("dataframe")
            if df is None or df.empty:
                st.info("执行成功，但未查询到符合条件的数据。")
            else:
                st.caption(f"共返回 {len(df)} 行，{len(df.columns)} 列。")
                if privacy_mode:
                    st.dataframe(mask_dataframe_for_privacy(df), use_container_width=True)
                    st.info(f"🔒 明细脱敏模式：实际返回 {len(df)} 行，明细已隐藏，仅展示表头结构。")
                    summary = build_numeric_summary(df)
                    if not summary.empty:
                        st.markdown("**数值列统计摘要（脱敏后仍可验证查询结果）**")
                        st.dataframe(summary, use_container_width=True)
                else:
                    show_df = df if len(df) <= 200 else df.head(200)
                    st.dataframe(show_df, use_container_width=True)
                    if len(df) > 200:
                        st.caption("结果超过 200 行，表格仅展示前 200 行。")
                    st.markdown("---")
                    st.subheader("📈 自动可视化")
                    auto_render_chart(df, current_question)

            if result.get("explain"):
                with st.expander("🔍 查看 EXPLAIN 执行计划"):
                    st.code(result["explain"], language="text")
        else:
            st.error("❌ 系统执行失败")
            st.code(result.get("error", "未知错误"), language="text")
            if result.get("sql"):
                st.subheader("最后一次尝试的 SQL")
                st.code(result["sql"], language="sql")


# ============== 主区域：历史查询详情 ==============
elif st.session_state.current_view == "history":
    st.title("🕘 历史查询详情")
    selected = st.session_state.selected_history

    if not selected:
        st.info("请在左侧“历史查询记录”中选择一条记录查看详情。")
    else:
        question_text = html.escape(str(selected.get("question", "")))
        time_val = selected.get("time", "N/A")
        try_time_val = selected.get("try_time", "N/A")
        row_count_val = selected.get("row_count", 0)
        is_success = bool(selected.get("success"))
        status_text = "成功" if is_success else "失败"
        status_color = "#1a7f37" if is_success else "#d1242f"
        status_bg = "#dafbe1" if is_success else "#ffebe9"

        st.markdown(f"""
        <div style="margin: 12px 0 24px 0; line-height: 1.9;">
            <div style="font-size: 18px; font-weight: 700; margin-bottom: 16px;">
                <span style="color: #57606a;">问题：</span>
                <span style="color: #0969da; font-size: 20px;">{question_text}</span>
            </div>
            <div style="display: flex; flex-wrap: wrap; gap: 40px; align-items: center; font-size: 18px;">
                <div>
                    <span style="color: #57606a; font-weight: 600;">耗时：</span>
                    <span style="color: #cf222e; font-weight: 800; font-size: 19px;">{time_val} 秒</span>
                </div>
                <div>
                    <span style="color: #57606a; font-weight: 600;">尝试次数：</span>
                    <span style="color: #24292f; font-weight: 700; font-size: 19px;">{try_time_val}</span>
                </div>
                <div>
                    <span style="color: #57606a; font-weight: 600;">返回行数：</span>
                    <span style="color: #24292f; font-weight: 700; font-size: 19px;">{row_count_val}</span>
                </div>
                <div>
                    <span style="color: #57606a; font-weight: 600;">状态：</span>
                    <span style="color: {status_color}; font-weight: 800; font-size: 19px; background: {status_bg}; padding: 2px 12px; border-radius: 6px;">{status_text}</span>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        if selected.get("sql"):
            st.subheader("💻 SQL")
            st.code(selected["sql"], language="sql")

        if not selected.get("success"):
            st.error("执行失败")
            st.code(selected.get("error", ""), language="text")
        else:
            hist_df = pd.DataFrame(selected.get("preview_records", []))
            if hist_df.empty:
                st.info(
                    "该历史记录没有保存明细预览。"
                    "请先清空历史，再重新查询一次；新记录会保存前 30 行预览。"
                )
            else:
                cols = selected.get("columns") or list(hist_df.columns)
                keep_cols = [c for c in cols if c in hist_df.columns]
                if keep_cols:
                    hist_df = hist_df[keep_cols]

                for col in hist_df.columns:
                    try:
                        converted = pd.to_numeric(hist_df[col])
                        if (
                            hist_df[col].notna().sum() > 0
                            and converted.notna().sum() == hist_df[col].notna().sum()
                        ):
                            hist_df[col] = converted
                    except Exception:
                        pass

                st.subheader("📊 查询结果")
                total_rows = selected.get("row_count", len(hist_df))
                st.caption(f"共返回 {total_rows} 行，{len(hist_df.columns)} 列。")

                if privacy_mode:
                    st.dataframe(mask_dataframe_for_privacy(hist_df), use_container_width=True)
                    st.info(
                        f"🔒 明细脱敏模式：实际返回 {total_rows} 行，明细已隐藏，仅展示表头结构。"
                    )
                    summary = build_numeric_summary(hist_df)
                    if not summary.empty:
                        st.markdown("**数值列统计摘要（脱敏后仍可验证查询结果）**")
                        st.caption("注：历史详情的统计摘要基于本地保存的前 30 行预览计算。")
                        st.dataframe(summary, use_container_width=True)
                else:
                    show_hist_df = hist_df if len(hist_df) <= 200 else hist_df.head(200)
                    st.dataframe(show_hist_df, use_container_width=True)
                    if len(hist_df) > 200:
                        st.caption("结果超过 200 行，表格仅展示前 200 行。")
                    st.markdown("---")
                    st.subheader("📈 自动可视化")
                    auto_render_chart(hist_df, selected.get("question", ""))


# ============== 主区域：业务指标字典 ==============
else:
    st.title("📖 业务指标字典")
    st.caption("YAML 语义层：统一业务指标与维度口径，作为 Prompt 元数据注入大模型。")

    cfg = load_yaml_config()
    metrics = cfg.get("metrics", [])
    dimensions = cfg.get("dimensions", [])
    tab_metrics, tab_dims = st.tabs([
        f"📊 业务指标（{len(metrics)}）",
        f"🧭 业务维度（{len(dimensions)}）",
    ])

    with tab_metrics:
        if not metrics:
            st.info("暂无业务指标定义。")
        else:
            cols = st.columns(2)
            for idx, m in enumerate(metrics):
                with cols[idx % 2]:
                    with st.container(border=True):
                        st.markdown(f"### {idx + 1}. `{m.get('name', '')}`")
                        st.caption(m.get("description", "无说明"))
                        st.markdown(f"**同义词：** {'、'.join(m.get('synonyms', [])) or '无'}")
                        st.markdown("**计算公式：**")
                        st.code(m.get("expr", ""), language="sql")
                        st.markdown(f"**来源表：** `{m.get('table', '')}`")

    with tab_dims:
        if not dimensions:
            st.info("暂无业务维度定义。")
        else:
            cols = st.columns(2)
            for idx, d in enumerate(dimensions):
                with cols[idx % 2]:
                    with st.container(border=True):
                        st.markdown(f"### {idx + 1}. `{d.get('name', '')}`")
                        st.caption(d.get("description", "无说明"))
                        st.markdown(f"**同义词：** {'、'.join(d.get('synonyms', [])) or '无'}")
                        st.markdown(f"**物理字段：** `{d.get('column', '')}`")
                        granules = " / ".join(d.get("granularities", []))
                        type_line = f"**类型：** `{d.get('type', '')}`"
                        if granules:
                            type_line += f" ｜ **粒度：** {granules}"
                        st.markdown(type_line)
                        st.markdown(f"**来源表：** `{d.get('table', '')}`")


# ============== 侧边栏 ==============
if st.session_state.current_view == "analysis":
    with st.sidebar:
        records = _sidebar_common("📜 历史查询记忆")
        if not records:
            st.info("暂无查询记录")
        else:
            for idx, rec in enumerate(reversed(records)):
                icon = "✅" if rec.get("success") else "❌"
                with st.expander(f"{icon} {rec.get('question', '')}"):
                    st.write(f"耗时：{rec.get('time', 'N/A')} 秒")
                    if rec.get("row_count"):
                        st.write(f"返回行数：{rec.get('row_count')}")
                    st.code(rec.get("sql", ""), language="sql")
                    if not rec.get("success"):
                        st.code(rec.get("error", ""), language="text")

                    if st.button(
                        "查看明细与图表",
                        key=f"hist_btn_{idx}_{rec.get('time')}_{abs(hash(rec.get('question', '')))}",
                    ):
                        st.session_state.selected_history = rec
                        st.session_state.current_view = "history"
                        st.session_state.sync_switch_to_history = True
                        st.rerun()

elif st.session_state.current_view == "history":
    with st.sidebar:
        records = _sidebar_common("📜 历史查询记录")
        if not records:
            st.info("暂无历史记录")
        else:
            selected = st.session_state.selected_history
            for idx, rec in enumerate(reversed(records)):
                icon = "✅" if rec.get("success") else "❌"
                is_selected = (
                    selected is not None
                    and rec.get("question") == selected.get("question")
                    and rec.get("time") == selected.get("time")
                )
                label = f"{'▶ ' if is_selected else ''}{icon} {rec.get('question', '')}"
                if st.button(
                    label,
                    key=f"jump_hist_{idx}_{rec.get('time')}_{abs(hash(rec.get('question', '')))}",
                    use_container_width=True,
                ):
                    st.session_state.selected_history = rec
                    st.rerun()

else:
    with st.sidebar:
        st.header("📘 业务指标字典")
        st.caption("右侧展示 YAML 语义层口径，统一业务指标与维度定义。")