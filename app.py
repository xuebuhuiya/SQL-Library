from __future__ import annotations

import html
import json
from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components

from services.sql_analyzer import analyze_sql
from services.sql_repository import SQLRepository


st.set_page_config(
    page_title="SQL Skill Library",
    page_icon="SQL",
    layout="wide",
)


@st.cache_resource
def get_repository() -> SQLRepository:
    return SQLRepository()


repo = get_repository()


def main() -> None:
    st.title("SQL Skill Library")

    add_tab, library_tab, detail_tab = st.tabs(["新增 SQL", "技能库", "详情"])

    with add_tab:
        render_add_tab()

    with library_tab:
        render_library_tab()

    with detail_tab:
        render_detail_tab()


def render_add_tab() -> None:
    left, right = st.columns([1.1, 0.9], gap="large")

    with left:
        database_type = st.selectbox(
            "数据库类型",
            ["Unknown", "PostgreSQL", "MySQL", "SQLite", "SQL Server", "Oracle"],
            index=0,
        )
        sql_text = st.text_area(
            "SQL / SQL 流程",
            height=300,
            placeholder="粘贴单条 SQL，或多步骤 SQL 流程...",
        )

        analyze_clicked = st.button("分析 SQL", type="primary", use_container_width=True)
        if analyze_clicked:
            try:
                st.session_state["analysis"] = analyze_sql(sql_text, database_type)
                st.success("分析完成，请在右侧确认后保存。")
            except ValueError as exc:
                st.error(str(exc))

    with right:
        analysis = st.session_state.get("analysis")
        if not analysis:
            st.info("粘贴 SQL 后点击分析，这里会显示结构化结果。")
            return

        st.subheader("分析结果")
        with st.form("save_analysis_form"):
            title = st.text_input("标题", value=analysis.get("title", ""))
            description = st.text_area("说明", value=analysis.get("description", ""), height=90)
            tags_text = st.text_input("标签", value=", ".join(analysis.get("tags", [])))
            risk_level = st.selectbox(
                "风险等级",
                ["低", "中", "高"],
                index=["低", "中", "高"].index(analysis.get("risk_level", "低"))
                if analysis.get("risk_level", "低") in ["低", "中", "高"]
                else 0,
            )
            scenario = st.text_input("业务场景", value=analysis.get("scenario", ""))

            with st.expander("查看 JSON"):
                st.json(analysis, expanded=False)

            submitted = st.form_submit_button("确认保存", type="primary", use_container_width=True)
            if submitted:
                analysis = dict(analysis)
                analysis["title"] = title.strip() or "未命名 SQL"
                analysis["description"] = description.strip()
                analysis["tags"] = [tag.strip() for tag in tags_text.split(",") if tag.strip()]
                analysis["risk_level"] = risk_level
                analysis["scenario"] = scenario.strip()
                item_id = repo.save_analysis(analysis)
                st.session_state["selected_item_id"] = item_id
                st.session_state.pop("analysis", None)
                st.success(f"已保存到技能库：#{item_id}")


def render_library_tab() -> None:
    filters = render_filters()
    items = repo.list_items(filters["keyword"], filters["tags"])

    st.subheader(f"技能库 ({len(items)})")
    if not items:
        st.info("还没有匹配的 SQL 资产。")
        return

    for item in items:
        with st.container(border=True):
            header_cols = st.columns([3, 1, 1, 1])
            header_cols[0].markdown(f"**{item['title']}**")
            header_cols[1].caption(item["item_type"])
            header_cols[2].caption(f"{item['risk_level']}风险")
            header_cols[3].caption(item["updated_at"])

            if item.get("description"):
                st.write(item["description"])

            render_tag_row(item.get("tags", []))

            action_cols = st.columns([1, 1, 5])
            if action_cols[0].button("查看", key=f"view_{item['id']}", use_container_width=True):
                st.session_state["selected_item_id"] = item["id"]
                st.rerun()
            if action_cols[1].button("删除", key=f"delete_{item['id']}", use_container_width=True):
                repo.delete_item(item["id"])
                if st.session_state.get("selected_item_id") == item["id"]:
                    st.session_state.pop("selected_item_id", None)
                st.rerun()


def render_detail_tab() -> None:
    items = repo.list_items()
    if not items:
        st.info("保存 SQL 后，这里会显示详情。")
        return

    item_ids = [item["id"] for item in items]
    selected_item_id = st.session_state.get("selected_item_id", item_ids[0])
    if selected_item_id not in item_ids:
        selected_item_id = item_ids[0]

    selected = st.selectbox(
        "选择 SQL 资产",
        item_ids,
        index=item_ids.index(selected_item_id),
        format_func=lambda item_id: _format_item_option(item_id, items),
    )
    st.session_state["selected_item_id"] = selected

    item = repo.get_item(selected)
    if item is None:
        st.warning("没有找到这条记录。")
        return

    st.subheader(item["title"])
    meta_cols = st.columns(4)
    meta_cols[0].metric("类型", item["item_type"])
    meta_cols[1].metric("风险", item["risk_level"])
    meta_cols[2].metric("数据库", item["database_type"] or "Unknown")
    meta_cols[3].metric("更新时间", item["updated_at"])

    if item.get("description"):
        st.write(item["description"])
    render_tag_row(item.get("tags", []))

    if item["item_type"] == "snippet":
        render_snippet_detail(item)
    else:
        render_chain_detail(item)


def render_snippet_detail(item: dict) -> None:
    st.markdown("#### SQL 原文")
    st.code(item.get("sql_text", ""), language="sql")
    button_cols = st.columns([1, 1, 4])
    with button_cols[0]:
        copy_button("复制原文", item.get("sql_text", ""), f"copy_raw_{item['id']}")
    with button_cols[1]:
        st.download_button(
            "导出 .sql",
            data=item.get("sql_text", ""),
            file_name=_build_export_name(item, "sql"),
            mime="text/plain",
            use_container_width=True,
        )

    st.markdown("#### 参数化 SQL")
    st.code(item.get("normalized_sql", ""), language="sql")

    info_cols = st.columns(3)
    info_cols[0].write("**SQL 类型**")
    info_cols[0].write(item.get("sql_type", "UNKNOWN"))
    info_cols[1].write("**涉及表**")
    info_cols[1].write(", ".join(item.get("tables", [])) or "-")
    info_cols[2].write("**参数**")
    info_cols[2].write(", ".join(item.get("params", [])) or "-")

    if item.get("notes"):
        st.info(item["notes"])


def render_chain_detail(item: dict) -> None:
    chain_cols = st.columns(4)
    chain_cols[0].write("**Chain 类型**")
    chain_cols[0].write(item.get("chain_type", "-"))
    chain_cols[1].write("**需要事务**")
    chain_cols[1].write("是" if item.get("requires_transaction") else "否")
    chain_cols[2].write("**人工确认**")
    chain_cols[2].write("是" if item.get("requires_manual_confirm") else "否")
    chain_cols[3].write("**参数**")
    chain_cols[3].write(", ".join(item.get("params", [])) or "-")

    full_sql = build_chain_sql(item)
    st.markdown("#### 全部 SQL")
    st.code(full_sql, language="sql")
    button_cols = st.columns([1, 1, 4])
    with button_cols[0]:
        copy_button("复制全部", full_sql, f"copy_chain_{item['id']}")
    with button_cols[1]:
        st.download_button(
            "导出 .sql",
            data=full_sql,
            file_name=_build_export_name(item, "sql"),
            mime="text/plain",
            use_container_width=True,
        )

    st.markdown("#### 执行步骤")
    for step in item.get("steps", []):
        with st.expander(f"Step {step['step_no']} · {step.get('name') or step.get('sql_type')}"):
            if step.get("purpose"):
                st.write(step["purpose"])
            st.code(step.get("sql", ""), language="sql")
            copy_button("复制单步", step.get("sql", ""), f"copy_step_{item['id']}_{step['step_no']}")

    if item.get("rollback_sql"):
        st.markdown("#### 回滚 SQL")
        st.code(item["rollback_sql"], language="sql")

    if item.get("notes"):
        st.info(item["notes"])


def render_filters() -> dict:
    with st.sidebar:
        st.header("筛选")
        keyword = st.text_input("关键词", placeholder="标题、说明、标签、SQL...")
        all_tags = repo.all_tags()
        selected_tags = st.multiselect("标签", options=all_tags)
        st.divider()
        st.caption("本地数据库")
        st.code(str(repo.db_path), language=None)
    return {"keyword": keyword, "tags": selected_tags}


def render_tag_row(tags: list[str]) -> None:
    if not tags:
        return
    st.markdown(" ".join(f"`{tag}`" for tag in tags))


def copy_button(label: str, text: str, key: str) -> None:
    payload = json.dumps(text)
    safe_label = html.escape(label)
    components.html(
        f"""
        <button
          id="{key}"
          style="width:100%;height:36px;border:1px solid #d0d7de;border-radius:6px;background:#ffffff;cursor:pointer;"
        >{safe_label}</button>
        <script>
        const button = document.getElementById("{key}");
        button.onclick = async () => {{
          await navigator.clipboard.writeText({payload});
          button.innerText = "已复制";
          setTimeout(() => button.innerText = "{safe_label}", 1200);
        }};
        </script>
        """,
        height=44,
    )


def build_chain_sql(item: dict) -> str:
    chunks = []
    for step in item.get("steps", []):
        chunks.append(f"-- Step {step['step_no']}: {step.get('name', '')}\n{step.get('sql', '')}")
    if item.get("rollback_sql"):
        chunks.append(f"-- Rollback\n{item['rollback_sql']}")
    return "\n\n".join(chunks)


def _format_item_option(item_id: int, items: list[dict]) -> str:
    item = next(item for item in items if item["id"] == item_id)
    return f"#{item_id} · {item['title']}"


def _build_export_name(item: dict, suffix: str) -> str:
    date = datetime.now().strftime("%Y%m%d")
    safe_title = re_safe_filename(item.get("title") or "sql")
    return f"{date}_{safe_title}.{suffix}"


def re_safe_filename(value: str) -> str:
    return "".join(char if char.isalnum() or char in "-_" else "_" for char in value)[:80]


if __name__ == "__main__":
    main()

