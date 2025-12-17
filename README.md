# 🧠 生产级 Text2SQL 智能 Agent（基于 LangGraph）

这是一个 **面向真实生产场景设计的 Text2SQL 智能 Agent**，  
用于将自然语言问题，自动转换为安全、可控、可观测的 SQL 查询。

## ✨ 项目特点

- 🧩 基于 LangGraph 的多 Agent 状态机架构
- 🧠 查询规划（Planner）→ SQL 生成 → 自我校验
- 🔐 基于 SQL AST 的安全防护（只允许 SELECT）
- 📊 使用 EXPLAIN 控制查询成本
- ♻️ 支持历史 SQL 语义复用（Memory）
- 🔌 路由器采用插件化设计（Strategy Pattern，可选开启）

## 🏗 系统架构概览

