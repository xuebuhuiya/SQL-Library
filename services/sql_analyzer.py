from __future__ import annotations

import re
from typing import Any


JsonDict = dict[str, Any]

WRITE_TYPES = {"UPDATE", "INSERT", "DELETE", "DROP", "TRUNCATE", "ALTER", "CREATE"}
HIGH_RISK_TYPES = {"DROP", "TRUNCATE", "ALTER"}
STEP_HINT_RE = re.compile(r"\b(step\s*\d+|步骤|先查|再改|验证|备份|回滚)\b", re.IGNORECASE)
PARAM_RE = re.compile(r":([a-zA-Z_][a-zA-Z0-9_]*)")
TABLE_PATTERNS = [
    re.compile(r"\bFROM\s+([a-zA-Z_][\w.]*)(?!\s*\()", re.IGNORECASE),
    re.compile(r"\bJOIN\s+([a-zA-Z_][\w.]*)(?!\s*\()", re.IGNORECASE),
    re.compile(r"\bUPDATE\s+([a-zA-Z_][\w.]*)(?!\s*\()", re.IGNORECASE),
    re.compile(r"\bINTO\s+([a-zA-Z_][\w.]*)(?!\s*\()", re.IGNORECASE),
    re.compile(r"\bDELETE\s+FROM\s+([a-zA-Z_][\w.]*)(?!\s*\()", re.IGNORECASE),
]


def analyze_sql(sql_text: str, database_type: str = "Unknown") -> JsonDict:
    cleaned = sql_text.strip()
    if not cleaned:
        raise ValueError("SQL 内容不能为空")

    statements = split_sql_statements(cleaned)
    is_chain = len(statements) > 1 or bool(STEP_HINT_RE.search(cleaned))

    if is_chain:
        return _analyze_chain(cleaned, statements, database_type)
    return _analyze_snippet(cleaned, database_type)


def split_sql_statements(sql_text: str) -> list[str]:
    statements: list[str] = []
    buffer: list[str] = []
    in_single = False
    in_double = False
    escaped = False

    for char in sql_text:
        buffer.append(char)
        if char == "\\" and not escaped:
            escaped = True
            continue

        if char == "'" and not in_double and not escaped:
            in_single = not in_single
        elif char == '"' and not in_single and not escaped:
            in_double = not in_double
        elif char == ";" and not in_single and not in_double:
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []

        escaped = False

    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)

    return statements or [sql_text.strip()]


def _analyze_snippet(sql_text: str, database_type: str) -> JsonDict:
    sql_type = detect_sql_type(sql_text)
    tables = extract_tables(sql_text)
    fields = extract_fields(sql_text)
    params = extract_params(sql_text)
    risk_level = detect_risk_level(sql_text, sql_type)
    tags = build_tags(sql_type, risk_level, tables, is_chain=False)

    return {
        "item_type": "snippet",
        "title": build_title(sql_type, tables),
        "description": build_description(sql_type, tables, is_chain=False),
        "tags": tags,
        "database_type": database_type,
        "sql_type": sql_type,
        "sql_text": sql_text,
        "normalized_sql": normalize_sql(sql_text),
        "tables": tables,
        "fields": fields,
        "params": params,
        "scenario": "",
        "risk_level": risk_level,
        "notes": build_notes(sql_type, risk_level, sql_text),
    }


def _analyze_chain(sql_text: str, statements: list[str], database_type: str) -> JsonDict:
    steps: list[JsonDict] = []
    all_tables: list[str] = []
    all_params: list[str] = []
    risk_levels: list[str] = []
    sql_types: list[str] = []

    for index, statement in enumerate(statements, start=1):
        sql_type = detect_sql_type(statement)
        tables = extract_tables(statement)
        params = extract_params(statement)
        risk_level = detect_risk_level(statement, sql_type)
        sql_types.append(sql_type)
        risk_levels.append(risk_level)
        all_tables.extend(tables)
        all_params.extend(params)
        steps.append(
            {
                "step_no": index,
                "name": f"第 {index} 步：{_type_name(sql_type)}",
                "sql_type": sql_type,
                "sql": statement,
                "purpose": build_description(sql_type, tables, is_chain=False),
                "depends_on": [] if index == 1 else [index - 1],
            }
        )

    risk_level = "高" if "高" in risk_levels else "中" if "中" in risk_levels else "低"
    has_write = any(sql_type in WRITE_TYPES for sql_type in sql_types)
    chain_type = detect_chain_type(sql_types)
    tables = sorted(set(all_tables))
    params = sorted(set(all_params))

    return {
        "item_type": "chain",
        "title": build_chain_title(chain_type, tables),
        "description": build_description("流程", tables, is_chain=True),
        "chain_type": chain_type,
        "tags": build_tags("Chain", risk_level, tables, is_chain=True) + [chain_type],
        "database_type": database_type,
        "risk_level": risk_level,
        "requires_transaction": has_write and len(steps) > 1,
        "requires_manual_confirm": has_write,
        "params": params,
        "steps": steps,
        "rollback_sql": "",
        "notes": build_chain_notes(risk_level, has_write),
    }


def detect_sql_type(sql_text: str) -> str:
    sql_without_comments = re.sub(r"--.*?$|/\*.*?\*/", " ", sql_text, flags=re.MULTILINE | re.DOTALL)
    match = re.search(r"\b(SELECT|WITH|UPDATE|INSERT|DELETE|DROP|TRUNCATE|ALTER|CREATE)\b", sql_without_comments, re.IGNORECASE)
    if not match:
        return "UNKNOWN"
    sql_type = match.group(1).upper()
    return "SELECT" if sql_type == "WITH" else sql_type


def detect_risk_level(sql_text: str, sql_type: str) -> str:
    normalized = sql_text.upper()
    if sql_type in HIGH_RISK_TYPES:
        return "高"
    if sql_type in {"UPDATE", "DELETE"} and " WHERE " not in f" {normalized} ":
        return "高"
    if sql_type in {"UPDATE", "INSERT", "DELETE", "CREATE"}:
        return "中"
    return "低"


def detect_chain_type(sql_types: list[str]) -> str:
    if all(sql_type == "SELECT" for sql_type in sql_types):
        return "query_only_chain"
    if _contains_sequence(sql_types, ["SELECT", "UPDATE", "SELECT"]):
        return "query_update_verify"
    if "DELETE" in sql_types and any(sql_type in {"CREATE", "SELECT"} for sql_type in sql_types):
        return "delete_with_backup"
    if "INSERT" in sql_types and "SELECT" in sql_types:
        return "insert_then_check"
    if "UPDATE" in sql_types and "SELECT" in sql_types:
        return "compare_before_after"
    return "maintenance_script"


def extract_tables(sql_text: str) -> list[str]:
    tables: set[str] = set()
    for pattern in TABLE_PATTERNS:
        tables.update(match.group(1) for match in pattern.finditer(sql_text))
    return sorted(tables)


def extract_fields(sql_text: str) -> list[str]:
    if detect_sql_type(sql_text) != "SELECT":
        return []
    match = re.search(r"\bSELECT\s+(.*?)\s+FROM\b", sql_text, re.IGNORECASE | re.DOTALL)
    if not match:
        return []
    raw_fields = match.group(1).strip()
    if raw_fields == "*":
        return ["*"]
    fields = []
    for field in raw_fields.split(","):
        cleaned = re.sub(r"\s+AS\s+.*$", "", field.strip(), flags=re.IGNORECASE)
        cleaned = cleaned.split()[-1] if " " in cleaned else cleaned
        fields.append(cleaned)
    return [field for field in fields if field]


def extract_params(sql_text: str) -> list[str]:
    return sorted(set(PARAM_RE.findall(sql_text)))


def normalize_sql(sql_text: str) -> str:
    normalized = re.sub(r"'[^']*'", ":value", sql_text)
    normalized = re.sub(r"\b\d{4}-\d{2}-\d{2}(?:\s+\d{2}:\d{2}:\d{2})?\b", ":datetime", normalized)
    normalized = re.sub(r"\b\d+(?:\.\d+)?\b", ":number", normalized)
    return normalized


def build_title(sql_type: str, tables: list[str]) -> str:
    table_part = "、".join(tables) if tables else "数据"
    return f"{_type_name(sql_type)} {table_part}"


def build_chain_title(chain_type: str, tables: list[str]) -> str:
    table_part = "、".join(tables) if tables else "SQL"
    names = {
        "query_only_chain": "查询流程",
        "query_update_verify": "查询修改并验证",
        "delete_with_backup": "备份删除并验证",
        "insert_then_check": "插入并查询确认",
        "compare_before_after": "修改前后对比",
        "maintenance_script": "数据维护流程",
    }
    return f"{table_part} {names.get(chain_type, 'SQL 流程')}"


def build_description(sql_type: str, tables: list[str], is_chain: bool) -> str:
    table_part = "、".join(tables) if tables else "相关数据"
    if is_chain:
        return f"用于按步骤处理 {table_part} 的 SQL 流程。"
    return f"用于{_type_name(sql_type)} {table_part}。"


def build_tags(sql_type: str, risk_level: str, tables: list[str], is_chain: bool) -> list[str]:
    tags = ["SQL Chain" if is_chain else "SQL Snippet", sql_type, f"{risk_level}风险"]
    tags.extend(tables[:5])
    return list(dict.fromkeys(tags))


def build_notes(sql_type: str, risk_level: str, sql_text: str) -> str:
    if risk_level == "高":
        return "高风险 SQL，执行前请人工确认影响范围，并优先在事务中执行。"
    if sql_type in {"UPDATE", "DELETE"}:
        return "执行前建议先用 SELECT 确认 WHERE 条件命中的记录。"
    if detect_sql_type(sql_text) == "SELECT":
        return "只读查询，适合保存为可复用查询片段。"
    return ""


def build_chain_notes(risk_level: str, has_write: bool) -> str:
    if risk_level == "高":
        return "流程包含高风险步骤，建议补充备份、回滚 SQL 和人工确认。"
    if has_write:
        return "流程包含写操作，建议在事务中执行，并在执行前确认每一步影响范围。"
    return "只读流程，适合保存为排查或分析步骤。"


def _type_name(sql_type: str) -> str:
    names = {
        "SELECT": "查询",
        "UPDATE": "修改",
        "INSERT": "插入",
        "DELETE": "删除",
        "DROP": "删除结构",
        "TRUNCATE": "清空表",
        "ALTER": "修改结构",
        "CREATE": "创建对象",
        "UNKNOWN": "处理",
        "Chain": "流程",
    }
    return names.get(sql_type, sql_type)


def _contains_sequence(values: list[str], sequence: list[str]) -> bool:
    cursor = 0
    for value in values:
        if value == sequence[cursor]:
            cursor += 1
            if cursor == len(sequence):
                return True
    return False

