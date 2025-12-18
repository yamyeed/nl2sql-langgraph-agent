# ============================================
# NL2SQL Agent 
# ============================================
import os
import yaml
import json
import datetime
import logging
from typing import TypedDict, Annotated, List, Literal, Optional

# --- LangChain / LangGraph Imports ---
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.pydantic_v1 import BaseModel, Field
from langgraph.graph import StateGraph, END

# ==========================================
# 模块 1: 配置加载器 (Singleton Pattern)
# 对应任务 3: 配置测试
# ==========================================
class ConfigManager:
    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConfigManager, cls).__new__(cls)
            cls._instance._load_config()
        return cls._instance

    def _load_config(self, path="dev.yaml"):
        if not os.path.exists(path):
            raise FileNotFoundError(f"CRITICAL: 配置文件 {path} 不存在！")
        
        with open(path, 'r', encoding='utf-8') as f:
            self._config = yaml.safe_load(f)
        
        # 简单的目录检查，确保日志目录存在
        log_path = self._config['logging']['file_path']
        os.makedirs(os.path.dirname(log_path), exist_ok=True)

    @property
    def config(self):
        return self._config

# 初始化配置
cfg = ConfigManager().config

# ==========================================
# 模块 2: 状态定义 (State Management)
# ==========================================
class IntentResult(BaseModel):
    """意图分析的结构化输出定义"""
    query_type: Literal["statistic", "query", "sort", "unknown"] = Field(
        ..., 
        description="STATISTIC: 涉及聚合(sum, avg, count); QUERY: 简单信息检索; SORT: 涉及排名或排序"
    )
    target_tables: List[str] = Field(
        default=[], 
        description="根据问题推测可能涉及的表名 (例如: orders, customers, products)"
    )
    keywords: List[str] = Field(
        default=[], 
        description="提取的关键业务实体或过滤条件 (例如: 'New York', 'Laptop', '大于100')"
    )
    complexity: Literal["simple", "complex"] = Field(
        description="Simple: 单表查询; Complex: 多表JOIN或嵌套查询"
    )

class AgentState(TypedDict):
    """定义在 Graph 节点间传递的数据结构"""
    user_input: str
    intent: Optional[dict]  # 存储 IntentResult.dict()
    generated_sql: Optional[str]
    final_answer: Optional[str]
    error: Optional[str]

# ==========================================
# 模块 3: 节点实现 (Node Implementation)
# ==========================================

# --- 任务 1: 扩展 Intent 解析 ---
def parse_intent_node(state: AgentState):
    """
    节点：意图识别
    功能：分析自然语言，提取结构化元数据，不进行具体查询。
    """
    print(f"\n🚀 [Node: Intent] 正在分析: {state['user_input']}")
    
    # 1. 初始化 LLM
    llm = ChatOpenAI(
        model=cfg['llm']['model_name'],
        temperature=cfg['llm']['temperature']
    )
    
    # 2. 绑定结构化输出 (Structured Output)
    structured_llm = llm.with_structured_output(IntentResult)
    
    # 3. Prompt Engineering
    system_prompt = """你是一个资深的数据库架构师。
    请分析用户的自然语言输入，并将其转化为结构化的意图描述。
    不要尝试回答问题，只提取元数据。
    
    已知表结构提示:
    - customers (id, name, city, age)
    - orders (order_id, customer_id, product, amount, order_date)
    """
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{input}")
    ])
    
    # 4. 执行链
    chain = prompt | structured_llm
    
    try:
        result: IntentResult = chain.invoke({"input": state['user_input']})
        print(f"   ✅ 类型: {result.query_type} | 复杂度: {result.complexity}")
        print(f"   🔑 关键词: {result.keywords}")
        
        # 将 Pydantic 对象转为 dict 存入 state
        return {"intent": result.dict()}
        
    except Exception as e:
        return {"error": f"Intent Parsing Failed: {str(e)}"}

# --- 模拟 SQL 生成节点 (为了让流程完整) ---
def sql_generation_mock_node(state: AgentState):
    """
    节点：(模拟) SQL 生成
    注意：这是后续 M2 任务的占位符，这里仅作演示
    """
    print(f"\n⚙️ [Node: SQL Gen] 基于意图生成 SQL...")
    intent = state.get("intent", {})
    
    # 简单的模拟逻辑
    if intent.get("query_type") == "statistic":
        sql = "SELECT count(*) FROM orders WHERE ..."
    else:
        sql = "SELECT * FROM customers LIMIT 10"
        
    return {"generated_sql": sql}

# --- 任务 2: 添加日志节点 ---
def log_node(state: AgentState):
    """
    节点：审计日志
    功能：将一次完整的交互链路记录到文件，用于可观测性分析。
    """
    log_file = cfg['logging']['file_path']
    print(f"\n📝 [Node: Logging] 写入审计日志 -> {log_file}")
    
    log_entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "input": state["user_input"],
        "intent_analysis": state.get("intent"),
        "generated_sql": state.get("generated_sql"),
        "status": "error" if state.get("error") else "success",
        "error_msg": state.get("error")
    }
    
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
    except IOError as e:
        print(f"❌ [Error] 无法写入日志: {e}")
        
    # 日志节点通常不修改 State，或者只返回一个完成标记
    return {}

# ==========================================
# 模块 4: 构建图 (Graph Construction)
# ==========================================
def build_graph():
    workflow = StateGraph(AgentState)

    # 1. 添加节点
    workflow.add_node("parse_intent", parse_intent_node)
    workflow.add_node("generate_sql", sql_generation_mock_node) # 这是一个占位节点
    workflow.add_node("audit_log", log_node)

    # 2. 定义边 (Edges)
    # Start -> Intent -> SQL -> Log -> End
    workflow.set_entry_point("parse_intent")
    
    workflow.add_edge("parse_intent", "generate_sql")
    workflow.add_edge("generate_sql", "audit_log")
    workflow.add_edge("audit_log", END)

    return workflow.compile()

# ==========================================
# 主程序入口
# ==========================================
if __name__ == "__main__":
    # 检查 API Key
    if "OPENAI_API_KEY" not in os.environ:
        print("⚠️ 警告: 未检测到 OPENAI_API_KEY，请确保已设置环境变量。")
    
    # 构建 App
    app = build_graph()
    
    # 测试用例
    test_inputs = [
        "统计一下 New York 用户的平均订单金额是多少？",
        "查询 Alice 的所有订单详情",
        "帮我按消费金额从高到低列出前5名客户"
    ]
    
    print(f"🏁 开始测试 {cfg['app']['name']} (Env: {cfg['app']['env']})")
    
    for user_query in test_inputs:
        print("-" * 50)
        initial_state = {"user_input": user_query}
        
        # 运行图
        result = app.invoke(initial_state)
        
    print("-" * 50)
    print("🎉 测试结束。请检查 logs/query_audit.jsonl 文件。")

