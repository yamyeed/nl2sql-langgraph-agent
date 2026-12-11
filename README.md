# NL2SQL LangGraph Agent

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

基于 **LangGraph** 的安全、可控、可观测 NL2SQL 多智能体架构：将自然语言问题转化为只读 SQL 查询，结合 **SQL AST 安全校验（`sqlglot`）**、**`EXPLAIN` 成本拦截**、**自愈重试环**、**高危操作人工审批（Human-in-the-loop）** 与 **JSONL 审计日志**。

A safe, observable NL2SQL multi-agent workflow built with LangGraph, featuring deterministic SQL AST read-only guards, `EXPLAIN QUERY PLAN` cost checks, self-healing retry loops, human-in-the-loop approval, and structured JSONL audit logging.

---

## 核心特性 / Key Features

- **多节点 LangGraph 状态机**：意图识别（`IntentResult` 结构化输出）→ Schema 注入 → SQL 生成 → 安全路由 → 执行 / 自愈修正 → 结果合成 → 审计日志。
- **确定性安全护栏（Guardrails）**：
  - 高危 SQL 拦截（`DELETE` / `UPDATE` / `DROP` / `ALTER` / `TRUNCATE` / `INSERT` / `GRANT` / `REVOKE`）触发 **Human-in-the-loop** 人工审批节点；
  - 模块化管线支持 `sqlglot` AST 校验（仅放行 `SELECT`）与 `EXPLAIN QUERY PLAN` 执行计划预检。
- **自愈重试循环（Self-healing Loop）**：SQL 执行报错时携带错误信息自动回环修正，最多重试 3 次（`MAX_RETRIES = 3`）。
- **可观测与插件扩展**：每次交互写入 `logs/query_audit.jsonl`；`src/plugins/` 提供可插拔的策略路由（`RouterStrategy`）、历史 SQL 记忆（`SQLMemory`）及异常检测插件（`DetectionPlugin`）。

---

## 架构流程 / Architecture

### 1. 主运行管线（`src/main.py`）

```mermaid
flowchart TD
    A[parse_intent] --> B[generate_sql]
    B --> C{check_safety_router}
    C -- risky SQL --> D[human_approval]
    C -- safe SQL --> E[execute_sql]
    D -- approved --> E
    D -- rejected --> G[synthesize_answer]
    E -- error & retries < 3 --> F[prepare_retry]
    F --> B
    E -- success or max retries --> G
    G --> H[audit_log]
    H --> I([END])
```

### 2. 模块化 Agent & 插件管线（`src/agent/graph.py` + `src/plugins/`）

```text
router (RouterStrategy) → memory (SQLMemory) → sql_generate → sql_guard (sqlglot AST) → explain (EXPLAIN QUERY PLAN) → execute → analysis (ResultAnalystAgent) → detection (DetectionPlugin[])
```

---

## 目录结构 / Project Structure

```text
.
├── dev.yaml                              # 应用、LLM、日志与数据库 URI 配置
├── requirements.txt                      # Python 依赖
├── LICENSE
└── src/
    ├── main.py                           # 完整可运行主程序（含安全路由、人工审批、自愈重试与审计）
    ├── agent/
    │   ├── db.py                         # SQLite 示例库（customers / orders）初始化工具
    │   ├── graph.py                      # 模块化多 Agent + 插件 LangGraph 编排
    │   ├── sql_agent.py                  # SQL 生成 Agent
    │   └── analyst_agent.py              # 查询结果业务解读 Agent
    └── plugins/
        ├── router.py                     # 路由策略接口（Strategy Pattern）
        ├── memory.py                     # 历史 SQL 记忆缓存
        ├── explain.py                    # EXPLAIN QUERY PLAN 成本检查
        ├── detection.py                  # 异常检测插件基类
        ├── detect_history_drift.py       # 历史结果漂移检测
        ├── detect_query_behavior.py      # 查询行为与执行计划检测
        └── detect_result.py              # 结果集异常检测
```

---

## 快速开始 / Quick Start

### 1. 安装依赖

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 初始化示例 SQLite 数据库

`dev.yaml` 默认指向 `sqlite:///ecommerce.db`，可先用内置脚本生成示例表与测试数据（`customers`、`orders`）：

```bash
PYTHONPATH=src python -c "from agent.db import init_db; init_db()"
```

### 3. 配置 API Key 与运行参数

设置环境变量（支持 OpenAI 或兼容 OpenAI 接口的模型，可在 `dev.yaml` 中调整 `llm.model_name`）：

```bash
export OPENAI_API_KEY="your-api-key"
```

### 4. 运行

```bash
python src/main.py
```

运行后将依次执行内置测试查询与高危语句拦截演示（需在终端输入 `yes` / `no` 决定是否放行），并在 `logs/query_audit.jsonl` 生成审计日志。

---

## 配置说明（`dev.yaml`）

```yaml
app:
  name: "nl2sql-langgraph-agent"
  version: "1.0.0"
  env: "dev"

llm:
  model_name: "gpt-4o-mini" # 或 qwen-turbo 等 OpenAI 兼容模型
  temperature: 0.2

logging:
  file_path: "logs/query_audit.jsonl"
  enable_console: true

db:
  uri: "sqlite:///ecommerce.db"
```

## License

[MIT](LICENSE)
