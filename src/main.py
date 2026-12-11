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
from langchain_community.utilities import SQLDatabase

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
        log_dir = os.path.dirname(log_path)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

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
    user_input: str
    intent: Optional[dict]
    schema_context: Optional[str]
    generated_sql: Optional[str]
    query_result: Optional[str]
    final_answer: Optional[str]
    error: Optional[str]
    retry_count: int  #  记录重试次数
# ==========================================
# 模块 3: 节点实现 (Node Implementation)
# ==========================================
# --- 扩展 Intent 解析 ---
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

# ---  SQL 生成节点  ---
def generate_sql_node(state: AgentState):
    print(f"\n⚙️ [Node: Generate SQL] ...")
    
    intent = state.get("intent", {})
    # 获取当前的重试次数，默认为 0
    current_retries = state.get("retry_count", 0)
    
    # 1. 准备 Schema (同前)
    target_tables = intent.get("target_tables", [])
    if not state.get("schema_context"):
        schema_context = db_manager.get_table_info(target_tables)
    else:
        schema_context = state["schema_context"] # 复用已有 schema，减少 DB IO
        
    llm = ChatOpenAI(model=cfg['llm']['model_name'], temperature=0)
    
    # 2. 动态构建 Prompt
    # 基础 Prompt
    system_prompt = f"""你是一个 SQL 生成专家。
    【数据库 Schema】
    {schema_context}
    """
    
    user_prompt = f"用户问题: {state['user_input']}"
    
    # --- 关键逻辑: 注入错误上下文 ---
    last_error = state.get("error")
    if last_error and current_retries > 0:
        print(f"   ⚠️ 检测到上一轮错误，正在进行第 {current_retries} 次修正...")
        # 追加错误信息到 User Prompt
        user_prompt += f"""
        \n\n【重要】上一轮生成的 SQL 执行失败！
        错误生成的 SQL: {state.get('generated_sql')}
        数据库报错信息: {last_error}
        
        请分析报错原因，并生成修正后的 SQL。
        """
    
    # 3. 生成
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", user_prompt)
    ])
    
    chain = prompt | llm
    try:
        response = chain.invoke({})
        sql = response.content.strip().replace("```sql", "").replace("```", "")
        print(f"   💻 生成 SQL (v{current_retries}): {sql}")
        
        # 返回更新的状态
        return {
            "generated_sql": sql, 
            "schema_context": schema_context,
            # 注意：这里不清除 error，error 清除逻辑在 execute 节点成功后处理
            # 或者在条件边里判断
        }
    except Exception as e:
        return {"error": f"SQL Gen Failed: {str(e)}"}


# --- 路由: 安全检查 ---
def check_safety_router(state: AgentState) -> Literal["approve", "execute"]:
    """
    决定下一步：
    - 如果 SQL 包含高危词 -> 进入人工审批 (approve)
    - 否则 -> 直接执行 (execute)
    """
    sql = state.get("generated_sql", "")
    
    # 1. 检查是否高危
    if check_is_risky(sql):
        print(f"   🛡️ 路由决策: 检测到风险，转入人工审批。")
        return "approve"
    
    # 2. (可选) 也可以配置为“生产环境所有查询都需审批”
    # if cfg['app']['env'] == 'prod':
    #     return "approve"
        
    print(f"   🟢 路由决策: SQL 安全，直接执行。")
    return "execute"

# --- 路由: 审批结果分支 ---
def post_approval_router(state: AgentState) -> Literal["execute", "reject"]:
    """
    决定审批后的下一步：
    - 批准 -> 执行
    - 拒绝 -> 停止 (或者去合成节点说被拒了)
    """
    status = state.get("approval_status")
    if status == "approved":
        return "execute"
    else:
        return "reject"

# --- SQL 执行节点 (M2) ---
def execute_sql_node(state: AgentState):
    print(f"\n⚡ [Node: Execute SQL] 执行数据库查询...")
    
    sql = state.get("generated_sql")
    if not sql:
        return {"error": "No SQL generated"}
    
    try:
        # 使用 LangChain 的 run 方法执行
        # 这里的 fetch="all" 表示获取所有结果字符串
        result = db_manager.db.run(sql)
        print(f"   ✅ 执行成功，结果长度: {len(result)} chars")
        return {"query_result": result}
    except Exception as e:
        print(f"   ❌ 执行失败: {e}")
        return {"error": f"SQL Execution Failed: {str(e)}"}

# --- 结果合成节点 ---
def synthesize_answer_node(state: AgentState):
    """
    节点：结果合成
    功能：将 SQL 执行结果(List[Tuple]) 转化为自然语言回答。
    """
    print(f"\n🗣️ [Node: Synthesize] 正在组织语言...")
    
    user_input = state["user_input"]
    sql_query = state.get("generated_sql", "N/A")
    query_result = state.get("query_result", "")
    error = state.get("error")

    # 1. 如果之前步骤出错，进行优雅降级
    if error:
        return {
            "final_answer": f"抱歉，在处理您的请求时遇到了技术问题。\n错误信息: {error}\n如果您是管理员，请检查日志。"
        }

    # 2. 准备 Prompt
    # 注意：这里我们不仅给数据，还把 SQL 给 LLM，帮助它理解数据的语境
    llm = ChatOpenAI(model=cfg['llm']['model_name'], temperature=0.5) # 稍微增加一点温度，让语言更自然
    
    system_prompt = """你是一个智能数据分析助手。
    你的任务是根据用户的原始问题、执行的 SQL 语句以及数据库返回的原始数据，
    生成一个简洁、准确的自然语言回答。
    
    【要求】
    1. 如果数据结果为空，请友好地告知用户没有找到相关记录。
    2. 不要直接罗列数据元组，尝试将其整理成列表或摘要。
    3. 如果涉及金额，请注意保留两位小数并添加货币符号。
    4. 回答要直接，不要说“根据数据库结果...”之类的废话。
    """
    
    user_prompt = f"""
    【用户问题】: {user_input}
    【执行 SQL】: {sql_query}
    【原始数据】: {query_result}
    
    请生成回答：
    """
    
    # 3. 生成回答
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", user_prompt)
    ])
    
    chain = prompt | llm
    
    try:
        response = chain.invoke({})
        final_answer = response.content
        print(f"   🤖 最终回答: {final_answer}")
        return {"final_answer": final_answer}
    except Exception as e:
        return {"final_answer": "抱歉，生成回答时出现异常。", "error": str(e)}

# --- 添加日志节点 ---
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
# 模块 4: 构建图 (M6 最终版)
# ==========================================
def build_graph():
    workflow = StateGraph(AgentState)

    # 1. 添加节点
    workflow.add_node("parse_intent", parse_intent_node)
    workflow.add_node("generate_sql", generate_sql_node)
    workflow.add_node("human_approval", human_approval_node) # <--- 新增
    workflow.add_node("execute_sql", execute_sql_node)
    workflow.add_node("prepare_retry", prepare_retry_node)
    workflow.add_node("synthesize_answer", synthesize_answer_node)
    workflow.add_node("audit_log", log_node)

    # 2. 基础编排
    workflow.set_entry_point("parse_intent")
    workflow.add_edge("parse_intent", "generate_sql")
    
    # 3. [M6] 安全路由: Generate -> (Check) -> [Approval / Execute]
    workflow.add_conditional_edges(
        "generate_sql",
        check_safety_router,
        {
            "approve": "human_approval",
            "execute": "execute_sql"
        }
    )
    
    # 4. [M6] 审批后路由: Approval -> [Execute / Reject(Synthesize)]
    workflow.add_conditional_edges(
        "human_approval",
        post_approval_router,
        {
            "execute": "execute_sql",
            "reject": "synthesize_answer" # 拒绝后直接去合成回答，告知用户
        }
    )

    # 5. [M5] 执行后路由 (自我修正): Execute -> [Retry / Synthesize]
    workflow.add_conditional_edges(
        "execute_sql",
        should_continue,
        {
            "retry": "prepare_retry",
            "synthesize": "synthesize_answer"
        }
    )
    
    workflow.add_edge("prepare_retry", "generate_sql")
    workflow.add_edge("synthesize_answer", "audit_log")
    workflow.add_edge("audit_log", END)

    return workflow.compile()
# ==========================================
# 模块 5: 数据库管理器 (DB Manager)
# 对应任务: M3 Schema Ingestion
# ==========================================
class DBManager:
    _instance = None
    _db = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DBManager, cls).__new__(cls)
            # 使用 ConfigManager 获取 URI
            db_uri = cfg['db']['uri']
            # 初始化 SQLDatabase (LangChain 标准组件)
            cls._instance._db = SQLDatabase.from_uri(db_uri)
        return cls._instance

    @property
    def db(self):
        return self._db

    def get_table_info(self, table_names: List[str] = None) -> str:
        """
        根据表名列表获取 DDL (Create Table语句)
        如果 table_names 为空，则获取所有可用表
        """
        all_tables = self._db.get_usable_table_names()
        
        if not table_names:
            target_tables = all_tables
        else:
            # 过滤掉不存在的表，防止报错
            target_tables = [t for t in table_names if t in all_tables]
            # 如果过滤后为空（比如LLM幻觉出了个假表），则兜底返回所有表
            if not target_tables:
                target_tables = all_tables
        
        return self._db.get_table_info(target_tables)

# 初始化 DB
db_manager = DBManager()


# ==========================================
# 模块 6: 路由逻辑 (Router)
# 对应任务: M5 Loop Control
# ==========================================

MAX_RETRIES = 3

def should_continue(state: AgentState) -> Literal["retry", "synthesize"]:
    """
    决定下一步走向：
    - 如果执行成功 (无 error) -> synthesize
    - 如果有 error 且未达重试上限 -> retry
    - 如果有 error 但已达上限 -> synthesize (去报错)
    """
    error = state.get("error")
    retries = state.get("retry_count", 0)
    
    if error:
        if retries < MAX_RETRIES:
            print(f"   🔄 触发回滚修正 (剩余尝试: {MAX_RETRIES - retries - 1})")
            return "retry"
        else:
            print(f"   🛑 超过重试上限，放弃修正。")
            return "synthesize"
    
    print(f"   ✅ SQL 执行成功，进入合成阶段。")
    return "synthesize"

# 还需要一个小的辅助节点来增加计数器
def prepare_retry_node(state: AgentState):
    """
    节点：准备重试
    功能：增加计数器。
    (LangGraph 的设计模式：在回环的路上更新状态)
    """
    return {"retry_count": state.get("retry_count", 0) + 1}


# ==========================================
# 模块 7: 安全与审批 (Security & Approval)
# 对应任务: M6 Human-in-the-loop
# ==========================================
import re

def check_is_risky(sql: str) -> bool:
    """
    检查 SQL 是否包含高危操作 (增删改、删除表等)
    """
    if not sql:
        return False
        
    # 定义高危关键词
    risky_keywords = ["DELETE", "UPDATE", "DROP", "ALTER", "TRUNCATE", "INSERT", "GRANT", "REVOKE"]
    
    # 转大写并检查
    sql_upper = sql.upper()
    for kw in risky_keywords:
        # 使用简单的字符串包含检查，或者更严谨的正则边界检查
        if kw in sql_upper:
            return True
    return False

# --- 节点: 人工审批 ---
def human_approval_node(state: AgentState):
    """
    节点：人工审批
    功能：在控制台暂停，等待用户输入确认。
    """
    print(f"\n✋ [Node: Human Approval] 安全警报！检测到高危或敏感 SQL。")
    print(f"   ⚠️ 待执行 SQL: {state.get('generated_sql')}")
    
    # 在命令行中阻塞等待输入
    # 在实际 Web 应用中，这里会发送一个“待审批”状态给前端，然后结束当前运行
    user_decision = input("   👮‍♂️ 管理员，是否允许执行？(yes/no): ").strip().lower()
    
    if user_decision == "yes":
        print("   ✅ 管理员已批准。")
        return {"approval_status": "approved"}
    else:
        print("   ⛔ 管理员已拒绝。")
        # 我们可以注入一个错误信息，让后续流程知道被拒了
        return {
            "approval_status": "rejected", 
            "error": "User rejected the execution."
        }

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
   
    # ⚠️ 测试 M6 安全拦截
    risky_query = "把 Alice 的所有订单金额都改成 0"  # 这会诱导生成 UPDATE 语句
    
    print("-" * 50)
    print("🧨 测试高危操作拦截")
    app.invoke({"user_input": risky_query})


