# SQL Skill Library

SQL Skill Library 是一个用于保存、分析、检索和导出常用 SQL 的复用管理工具。

它的目标不是简单保存 SQL 原文，而是把 SQL 变成可解释、可分类、可检索、可复用、可导出的技能资产。

## 项目目标

用户粘贴 SQL 或 SQL 流程后，系统通过 AI 自动分析并生成结构化信息：

- 判断内容属于单条 `SQL Snippet` 还是多步骤 `SQL Chain`
- 生成标题、说明、标签、业务场景和注意事项
- 提取表名、字段名和参数
- 生成参数化 SQL
- 判断 SQL 类型和风险等级
- 保存到本地技能库，支持后续检索、复制和导出

## 核心对象

### SQL Snippet

适用于单条查询、统计、更新、插入或删除语句。

典型保存信息包括：

- SQL 原文
- 参数化 SQL
- 标题和说明
- 标签
- 涉及表和字段
- 参数列表
- 数据库类型
- SQL 类型
- 风险等级

### SQL Chain

适用于多步骤 SQL 执行流程，例如：

- 先查 - 修改 - 验证
- 备份 - 删除 - 验证
- 插入 - 查询确认
- 多表排查流程
- 异常数据修复流程

Chain 会额外保存步骤列表、步骤依赖、是否需要事务、是否需要人工确认、回滚 SQL 等信息。

## 第一版 MVP

第一版优先完成以下功能：

1. 新增 SQL
2. AI 自动判断 Snippet / Chain
3. AI 自动生成标题、说明、标签、参数和风险等级
4. 保存到 SQLite
5. 支持关键词检索
6. 支持标签筛选
7. 支持查看详情
8. 支持一键复制 SQL
9. Chain 支持复制全部和复制单步
10. 支持导出 `.sql` 文件
11. 支持 AI Provider 配置，预留 API / Local 双模式
12. 支持 JSON 校验和错误提示

## 本地运行

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

启动应用：

```powershell
python -m streamlit run app.py
```

默认访问地址：

```text
http://localhost:8501
```

配置文件可以参考 `.env.example`。当前初版默认使用 `AI_PROVIDER=rule`，也就是本地规则分析兜底，不需要 API Key 也能先保存和检索 SQL。

## 推荐技术方案

第一版建议使用轻量方案：

- 前端：Streamlit / Gradio / 简单 Web 页面
- 后端：Python
- 数据库：SQLite
- AI 分析：OpenAI-compatible API，例如 OpenAI、DeepSeek、Qwen 或本地模型服务
- 检索：关键词 + 标签

后续增强可以演进到：

- 前端：React / Vue
- 后端：FastAPI
- 数据库：PostgreSQL
- 向量检索：FAISS / Chroma / pgvector
- 本地模型：LM Studio / Ollama

## 文档

完整需求设计见：

- [SQL_Skill_Library_需求设计文档.md](./SQL_Skill_Library_需求设计文档.md)
