# SQL Skill Library 需求设计文档

## 1. 项目目标

构建一个类似 “Skill” 的 **SQL 复用管理工具**，用于保存、分析、检索和导出常用 SQL。

这个工具不只是保存 SQL 原文，而是把 SQL 变成一种可复用的“技能资产”：

```text
写完 SQL
→ AI 自动分析
→ 生成标题、标签、说明、参数、风险等级
→ 判断是单条 SQL 还是多步骤 SQL 流程
→ 保存到 SQL 技能库
→ 后续通过标签 / 关键词 / 语义检索
→ 一键复制到剪贴板或导出
```

最终目标是：

> 让 SQL 变成可解释、可分类、可检索、可复用、可导出的知识片段。

---

## 2. 核心对象设计

系统中主要有两类 SQL 资产：

1. **SQL Snippet：单条 SQL 片段**
2. **SQL Chain：多步骤 SQL 执行链**

---

## 2.1 SQL Snippet：单条 SQL 片段

适用于单个查询、统计、更新、插入或删除语句。

### 示例

```sql
SELECT time, station_id, p1, p2
FROM station_pressure
WHERE station_id = :station_id
AND time BETWEEN :start_time AND :end_time
ORDER BY time;
```

### 每条 SQL Snippet 建议保存的信息

```json
{
  "id": "snippet_001",
  "title": "查询指定站点时间范围内的供回水压力",
  "description": "用于查询某个站点在指定时间范围内的 P1/P2 压力数据。",
  "sql_text": "SELECT ...",
  "normalized_sql": "SELECT ... WHERE station_id = :station_id ...",
  "tags": ["压力数据", "站点查询", "时间范围", "P1", "P2"],
  "tables": ["station_pressure"],
  "fields": ["time", "station_id", "p1", "p2"],
  "params": ["station_id", "start_time", "end_time"],
  "database_type": "PostgreSQL",
  "sql_type": "SELECT",
  "scenario": "管网压力趋势分析",
  "risk_level": "低",
  "notes": "适合查询单站点时间序列压力数据。",
  "created_at": "2026-05-14",
  "updated_at": "2026-05-14"
}
```

---

## 2.2 SQL Chain：多步骤 SQL 执行链

有些 SQL 不是单条语句，而是一个组合流程，例如：

```text
Step 1：先查询目标数据
Step 2：执行 UPDATE 修改
Step 3：再次查询验证修改结果
```

这类内容建议单独设计成 **SQL Chain / SQL Workflow / SQL Recipe**。

### 典型场景

```text
先查 - 修改 - 验证
备份 - 删除 - 验证
插入 - 查询确认
多表排查流程
异常数据修复流程
数据维护脚本
```

### SQL Chain 示例

```sql
-- Step 1: 查询修改前状态
SELECT * FROM station WHERE station_id = :station_id;

-- Step 2: 修改站点状态
UPDATE station
SET status = :new_status
WHERE station_id = :station_id;

-- Step 3: 查询修改后状态
SELECT * FROM station WHERE station_id = :station_id;
```

### SQL Chain 建议保存的信息

```json
{
  "id": "chain_001",
  "title": "站点状态修改并验证",
  "description": "先查询指定站点当前状态，再修改状态，最后再次查询确认修改结果。",
  "chain_type": "query_update_verify",
  "tags": ["站点状态", "UPDATE", "先查后改", "修改验证", "数据维护"],
  "database_type": "PostgreSQL",
  "risk_level": "中",
  "requires_transaction": true,
  "requires_manual_confirm": true,
  "params": ["station_id", "new_status", "old_status"],
  "steps": [
    {
      "step_no": 1,
      "name": "查询修改前状态",
      "sql_type": "SELECT",
      "sql": "SELECT * FROM station WHERE station_id = :station_id;",
      "purpose": "确认目标站点存在，并查看当前状态。",
      "depends_on": []
    },
    {
      "step_no": 2,
      "name": "修改站点状态",
      "sql_type": "UPDATE",
      "sql": "UPDATE station SET status = :new_status WHERE station_id = :station_id;",
      "purpose": "修改指定站点状态。",
      "depends_on": [1]
    },
    {
      "step_no": 3,
      "name": "查询修改后状态",
      "sql_type": "SELECT",
      "sql": "SELECT * FROM station WHERE station_id = :station_id;",
      "purpose": "确认修改是否生效。",
      "depends_on": [2]
    }
  ],
  "rollback_sql": "UPDATE station SET status = :old_status WHERE station_id = :station_id;",
  "notes": "执行 UPDATE 前建议确认 Step 1 只命中目标记录。"
}
```

---

## 3. AI 分析流程

用户提交 SQL 后，AI 自动判断它属于：

```text
单条 SQL Snippet
```

还是：

```text
多步骤 SQL Chain
```

### 判断规则

```text
1. 只有一条 SQL，大多保存为 Snippet
2. 多条 SQL，保存为 Chain
3. 出现 Step、步骤、先查、再改、验证等描述，优先识别为 Chain
4. 出现 SELECT + UPDATE/DELETE/INSERT + SELECT 验证，识别为 Chain
5. 出现备份表、临时表、回滚语句，也优先识别为 Chain
```

---

## 4. AI 需要自动生成的内容

### 4.1 对 SQL Snippet 生成

```text
标题 title
用途说明 description
标签 tags
涉及表 tables
涉及字段 fields
参数 params
参数化 SQL normalized_sql
SQL 类型 sql_type
业务场景 scenario
风险等级 risk_level
注意事项 notes
```

---

### 4.2 对 SQL Chain 生成

除了通用信息外，还需要生成：

```text
执行步骤 steps
每一步名称 name
每一步作用 purpose
每一步 SQL 类型 sql_type
步骤依赖 depends_on
是否需要事务 requires_transaction
是否需要人工确认 requires_manual_confirm
是否需要回滚 rollback_sql
Chain 类型 chain_type
整体风险等级 risk_level
```

---

## 5. SQL Chain 类型分类

建议预设以下类型：

```text
query_only_chain
只查询流程

query_update_verify
先查 - 修改 - 验证

backup_update_verify
备份 - 修改 - 验证

delete_with_backup
备份 - 删除 - 验证

insert_then_check
插入 - 查询确认

compare_before_after
修改前后对比

maintenance_script
数据维护脚本

diagnostic_chain
问题排查链
```

---

## 6. 风险等级规则

### 6.1 低风险

通常是只读查询：

```sql
SELECT ...
```

特点：

```text
不修改数据
不改变表结构
只用于查询或统计
```

---

### 6.2 中风险

通常包括：

```sql
UPDATE ...
INSERT ...
```

但满足以下条件：

```text
有明确 WHERE 条件
影响范围可控
最好有查询验证步骤
最好可以回滚
```

---

### 6.3 高风险

包括：

```sql
DELETE
DROP
TRUNCATE
ALTER
UPDATE 无 WHERE
DELETE 无 WHERE
批量修改无明确筛选条件
```

高风险 SQL 应自动标记：

```json
{
  "risk_level": "高",
  "requires_manual_confirm": true,
  "requires_transaction": true
}
```

---

## 7. 检索功能

系统至少支持三种检索方式。

---

### 7.1 关键词检索

搜索范围包括：

```text
标题
描述
SQL 原文
标签
表名
字段名
备注
```

例如搜索：

```text
压力 时间范围
```

可以匹配到：

```text
查询指定站点时间范围内压力数据
查询泄漏前后压力变化
查询 P1/P2 数据
```

---

### 7.2 标签检索

可以通过标签筛选：

```text
压力数据
站点查询
泄漏事件
UPDATE
修改验证
仿真数据
真实数据
时间范围
```

支持多个标签组合，例如：

```text
压力数据 + 时间范围 + 真实数据
```

---

### 7.3 语义检索

用户可以用自然语言搜索：

```text
我想查某个站点在泄漏前后的压力变化
```

系统通过向量检索匹配相关 SQL。

第一版可以不做语义检索，先做关键词和标签检索。

后续可以加入：

```text
FAISS
Chroma
pgvector
SQLite + embedding 缓存
```

---

## 8. 一键复制与导出

### 8.1 SQL Snippet 支持

```text
复制原始 SQL
复制参数化 SQL
导出为 .sql 文件
导出 JSON 元数据
```

### 8.2 SQL Chain 支持

```text
复制全部 SQL
复制某一个 Step
导出完整流程为 .sql 文件
导出 JSON 配置
导出带注释的 SQL 文件
```

### 8.3 前端复制示例

```javascript
navigator.clipboard.writeText(sqlText);
```

### 8.4 Python 本地复制示例

```python
import pyperclip

pyperclip.copy(sql_text)
```

---

## 9. 前端页面建议

### 9.1 新增页面

第一版建议使用统一入口：

```text
粘贴 SQL / SQL 流程
点击 AI 分析
AI 判断 Snippet 或 Chain
用户确认后保存
```

也可以拆成两个入口：

```text
新增 SQL Snippet
新增 SQL Chain
```

但第一版统一入口更简单。

---

### 9.2 列表页面

展示字段：

```text
标题
类型：Snippet / Chain
标签
风险等级
数据库类型
更新时间
操作按钮
```

操作按钮：

```text
查看详情
复制 SQL
编辑
删除
导出
```

---

### 9.3 详情页面

#### Snippet 详情展示

```text
标题
说明
标签
SQL 原文
参数化 SQL
参数说明
涉及表
涉及字段
风险等级
备注
复制按钮
```

#### Chain 详情展示

```text
标题
说明
标签
风险等级
是否需要事务
是否需要人工确认
步骤列表
每一步 SQL
回滚 SQL
复制全部
复制单步
导出
```

---

## 10. 推荐技术方案

## 10.1 第一版轻量方案

适合个人使用，快速开发。

```text
前端：Streamlit / Gradio / 简单 Web 页面
后端：Python
数据库：SQLite
AI 分析：OpenAI / DeepSeek / Qwen / 本地模型
检索：关键词 + 标签
复制：pyperclip 或浏览器 clipboard API
```

### 推荐目录结构

```text
sql_skill_library/
├── app.py
├── data/
│   └── sql_skill.db
├── prompts/
│   └── analyze_sql_prompt.md
├── services/
│   ├── sql_analyzer.py
│   ├── sql_repository.py
│   ├── search_service.py
│   └── export_service.py
└── README.md
```

---

## 10.2 后续增强方案

适合和 Agent / RAG 系统结合。

```text
前端：React / Vue
后端：FastAPI
数据库：PostgreSQL
向量库：FAISS / Chroma / pgvector
AI：LLM 自动分析 SQL
检索：标签检索 + 关键词检索 + 语义检索
```

### 增强版结构

```text
sql_skill_library/
├── backend/
│   ├── main.py
│   ├── routers/
│   │   └── sql_items.py
│   ├── services/
│   │   ├── analyze_service.py
│   │   ├── search_service.py
│   │   ├── export_service.py
│   │   └── provider_service.py
│   └── database/
│       └── models.py
├── frontend/
│   └── SQLSkillManager
└── data/
    └── sql_skill.db
```

---

## 11. 数据库表设计建议

### 11.1 sql_items 表

用于保存 Snippet 和 Chain 的公共信息。

```sql
CREATE TABLE sql_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_type TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    tags TEXT,
    database_type TEXT,
    risk_level TEXT,
    scenario TEXT,
    params TEXT,
    created_at TEXT,
    updated_at TEXT
);
```

说明：

```text
item_type = snippet 或 chain
tags / params 使用 JSON 字符串保存
```

---

### 11.2 sql_snippets 表

```sql
CREATE TABLE sql_snippets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    sql_text TEXT NOT NULL,
    normalized_sql TEXT,
    sql_type TEXT,
    tables_used TEXT,
    fields_used TEXT,
    notes TEXT,
    FOREIGN KEY (item_id) REFERENCES sql_items(id)
);
```

---

### 11.3 sql_chains 表

```sql
CREATE TABLE sql_chains (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL,
    chain_type TEXT,
    requires_transaction INTEGER,
    requires_manual_confirm INTEGER,
    rollback_sql TEXT,
    notes TEXT,
    FOREIGN KEY (item_id) REFERENCES sql_items(id)
);
```

---

### 11.4 sql_chain_steps 表

```sql
CREATE TABLE sql_chain_steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chain_id INTEGER NOT NULL,
    step_no INTEGER NOT NULL,
    name TEXT,
    sql_type TEXT,
    sql_text TEXT NOT NULL,
    purpose TEXT,
    depends_on TEXT,
    FOREIGN KEY (chain_id) REFERENCES sql_chains(id)
);
```

---

## 12. AI Provider 选择：API Key 还是本地轻量模型

这个项目的 AI 任务主要是：

```text
SQL 分析
生成标题
生成标签
提取表名 / 字段名
判断风险等级
识别 Snippet / Chain
生成参数化 SQL
```

这些任务对模型的结构化输出能力要求较高，尤其是 JSON 输出稳定性。

---

## 12.1 推荐结论

建议：

```text
第一版先用 API Key
后续再加入本地轻量模型作为可选模式
```

原因是第一版最重要的是把功能跑通，而不是一开始就花大量时间处理本地模型部署、格式、稳定性和 JSON 修复问题。

---

## 12.2 API Key 模式

### 优点

```text
效果稳定
JSON 输出更可靠
不需要管理本地模型
开发成本低
适合快速做 MVP
```

### 缺点

```text
需要联网
有调用费用
SQL 会发送到外部模型
```

如果 SQL 不涉及敏感生产数据，只是表结构、查询逻辑、测试 SQL，API Key 是第一版最方便的选择。

---

## 12.3 本地轻量模型模式

适合作为后续的隐私模式。

### 优点

```text
数据不出本机
长期使用成本低
可以离线用
适合公司内部敏感 SQL
```

### 缺点

```text
结构化输出不一定稳定
小模型容易漏字段、乱 JSON
需要维护模型服务
复杂 SQL Chain 分析可能不如 API
```

对于复杂 SQL Chain，本地小模型可能出现：

```text
漏掉 UPDATE 风险
把多条 SQL 错判成单条
生成不合法 JSON
错误提取表名 / 字段名
错误生成参数化 SQL
```

因此不建议第一版完全依赖本地轻量模型。

---

## 12.4 推荐做成双模式

配置中保留 AI Provider：

```yaml
ai:
  provider: "api"  # api / local

  api:
    base_url: "https://api.xxx.com/v1"
    api_key: "your_api_key"
    model: "deepseek-chat"

  local:
    base_url: "http://localhost:1234/v1"
    api_key: "lm-studio"
    model: "local-model-name"
```

这样无论是：

```text
DeepSeek API
OpenAI API
Qwen API
LM Studio 本地模型
Ollama 本地模型
```

都可以尽量走 OpenAI-compatible API。

---

## 12.5 推荐调用架构

```text
SQL 输入
  ↓
AI Analyzer
  ↓
根据配置选择模型
  ├── API 模式：DeepSeek / OpenAI / Qwen
  └── Local 模式：LM Studio / Ollama
  ↓
返回 JSON
  ↓
JSON 校验
  ↓
保存到 SQLite
```

注意：

> 一定要加 JSON 校验和兜底解析，不要完全相信模型输出。

---

## 12.6 简单配置示例

```python
AI_PROVIDER = "api"  # api / local

API_CONFIG = {
    "base_url": "https://api.deepseek.com/v1",
    "api_key": "your_api_key",
    "model": "deepseek-chat"
}

LOCAL_CONFIG = {
    "base_url": "http://localhost:1234/v1",
    "api_key": "lm-studio",
    "model": "local-model-name"
}
```

统一封装：

```python
def analyze_sql_with_ai(sql_text: str) -> dict:
    """
    输入 SQL 文本，返回结构化 JSON 分析结果。
    """
```

后面从 API 切到本地时，只改配置，不改业务代码。

---

## 12.7 自动策略建议

后续可以加入自动分流：

```text
普通 SELECT → 本地模型分析
复杂 Chain / UPDATE / DELETE / DROP → API 分析
```

或者：

```text
非敏感 SQL → API
敏感 SQL → 本地模型
```

---

## 13. AI 分析 Prompt 模板

可以让 Codex 或 Agent 使用下面这个 Prompt。

```text
你是一个 SQL Skill Library 的 SQL 分析助手。

用户会提供一段 SQL 或多个 SQL 组成的流程。请你分析该内容，并输出严格 JSON。

你需要先判断它是：
1. snippet：单条 SQL 片段
2. chain：多步骤 SQL 执行链

如果是 snippet，请输出：
- item_type
- title
- description
- tags
- database_type
- sql_type
- sql_text
- normalized_sql
- tables
- fields
- params
- scenario
- risk_level
- notes

如果是 chain，请输出：
- item_type
- title
- description
- chain_type
- tags
- database_type
- risk_level
- requires_transaction
- requires_manual_confirm
- params
- steps
- rollback_sql
- notes

steps 中每一步需要包含：
- step_no
- name
- sql_type
- sql
- purpose
- depends_on

分析要求：
1. 不要修改 SQL 的核心逻辑。
2. 如果 SQL 中包含具体时间、站点 ID、阈值、状态值，请尽量参数化。
3. 如果 SQL 中存在 UPDATE、INSERT、DELETE、DROP、TRUNCATE、ALTER 等写操作或结构变更，需要提高风险等级。
4. 如果 UPDATE 或 DELETE 没有 WHERE 条件，风险等级必须为高。
5. 如果流程中有写操作，requires_manual_confirm 应该为 true。
6. 如果流程中有多个步骤且包含写操作，requires_transaction 应该为 true。
7. 如果流程是 SELECT → UPDATE → SELECT，应识别为 query_update_verify。
8. 输出必须是合法 JSON，不要输出额外解释文本。
```

---

## 14. 第一版 MVP 功能清单

第一版建议只做这些：

```text
1. 新增 SQL
2. AI 自动判断 Snippet / Chain
3. AI 自动生成标题、说明、标签、参数、风险等级
4. 保存到 SQLite
5. 支持关键词检索
6. 支持标签筛选
7. 支持查看详情
8. 支持一键复制 SQL
9. Chain 支持复制全部和复制单步
10. 支持导出 .sql 文件
11. 支持 AI Provider 配置：API / Local 预留
12. 支持 JSON 校验和错误提示
```

---

## 15. 后续可扩展功能

后面可以再加：

```text
1. 语义检索 / RAG
2. SQL 自动格式化
3. SQL 风险检查
4. SQL 方言转换，例如 MySQL 转 PostgreSQL
5. 参数填写后生成最终 SQL
6. 执行前检查 WHERE 条件
7. 自动生成 rollback SQL
8. 和数据库连接后直接执行查询
9. 和 Agent 系统集成
10. 常用 SQL 推荐
11. SQL 使用次数统计
12. 收藏 / 置顶常用 SQL
13. 导入历史 SQL 文件并批量分析
14. 团队共享 SQL Skill Library
```

---

## 16. 推荐命名

建议项目名：

```text
SQL Skill Library
```

内部模块：

```text
SQL Snippet：单条 SQL 片段
SQL Chain：多步骤 SQL 链
SQL Step：Chain 中的单个步骤
SQL Tag：标签
SQL Export：导出模块
SQL Search：检索模块
AI Analyzer：AI 分析模块
AI Provider：模型调用模块
```

整体结构：

```text
SQL Skill Library
├── Snippets
│   └── 单条 SQL 复用
├── Chains
│   └── 多步骤 SQL 流程
├── Tags
│   └── 标签检索
├── AI Analyzer
│   └── 自动分析 SQL
├── AI Provider
│   └── API / 本地模型切换
└── Export
    └── 一键复制 / 导出
```

---

## 17. 一句话总结

这个工具的核心不是“保存 SQL”，而是：

> 把 SQL 变成可解释、可分类、可检索、可复用、可导出的技能资产。

第一版建议优先完成：

```text
SQL 输入
AI 分析
Snippet / Chain 判断
标签生成
风险判断
SQLite 保存
关键词 / 标签检索
一键复制
```

AI 模型建议：

```text
第一版用 API Key
代码结构预留本地模型模式
后续支持 LM Studio / Ollama
```
