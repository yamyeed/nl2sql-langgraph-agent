# ============================================
# NL2SQL Agent 
# ============================================

import sqlite3
import numpy as np
import sqlglot
from sqlglot import exp
from typing import TypedDict

from langchain_openai import ChatOpenAI
from langchain.prompts import PromptTemplate
from langchain.chains import LLMChain
from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits import SQLDatabaseToolkit
from langgraph.graph import StateGraph

# ============================================
# 1. Database Init (Infrastructure)
# ============================================

def init_db():
    conn = sqlite3.connect("ecommerce.db")
    c = conn.cursor()
    c.execute("PRAGMA foreign_keys = ON;")

    c.execute("""
    CREATE TABLE IF NOT EXISTS customers(
        id INTEGER PRIMARY KEY,
        name TEXT,
        age INTEGER,
        city TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS orders(
        order_id INTEGER PRIMARY KEY,
        customer_id INTEGER,
        product TEXT,
        amount REAL,
        order_date TEXT,
        FOREIGN KEY(customer_id) REFERENCES customers(id)
    )
    """)

    c.execute("DELETE FROM customers;")
    c.execute("DELETE FROM orders;")

    customers = [
        (1, "Alice", 30, "New York"),
        (2, "Bob", 45, "Los Angeles"),
        (3, "Charlie", 28, "New York"),
        (4, "Diana", 35, "Chicago"),
    ]

    orders = [
        (1, 1, "Laptop", 1200, "2024-01-01"),
        (2, 1, "Mouse", 25, "2024-01-02"),
        (3, 3, "Monitor", 300, "2024-02-01"),
    ]

    c.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", customers)
    c.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", orders)

    conn.commit()
    conn.close()


# ============================================
# 2. LLM / DB / Toolkit
# ============================================

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

db = SQLDatabase.from_uri("sqlite:///ecommerce.db")
toolkit = SQLDatabaseToolkit(db=db, llm=llm)

# ============================================
# 3. Memory (Semantic SQL Reuse)
# ============================================

SQL_MEMORY = []

def cosine(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

def embed(text):
    return llm.embeddings.create(
        model="text-embedding-3-small",
        input=text
    ).data[0].embedding

def retrieve_memory(question):
    q_vec = embed(question)
    best, score = None, 0
    for m in SQL_MEMORY:
        s = cosine(q_vec, m["vec"])
        if s > 0.85 and s > score:
            best, score = m, s
    return best["sql"] if best else None

def save_memory(question, sql):
    SQL_MEMORY.append({
        "question": question,
        "sql": sql,
        "vec": embed(question)
    })

# ============================================
# 4. Planner Agent
# ============================================

planner_prompt = PromptTemplate(
    input_variables=["question"],
    template="""
You are a senior data architect.
Analyze the question and output:
- Tables
- Joins
- Filters
- Aggregations
- Edge cases
"""
)

planner_chain = LLMChain(llm=llm, prompt=planner_prompt)

# ============================================
# 5. Result Validator
# ============================================

validator_prompt = PromptTemplate(
    input_variables=["question", "sql", "result"],
    template="""
Question: {question}
SQL: {sql}
Result: {result}

Does this fully answer the question?
Respond VALID or INVALID with reason.
"""
)

validator_chain = LLMChain(llm=llm, prompt=validator_prompt)

# ============================================
# 6. Explain / Cost Agent
# ============================================

def explain(sql):
    try:
        return db.run(f"EXPLAIN QUERY PLAN {sql}")
    except:
        return ""

def expensive(plan):
    return "SCAN" in plan.upper()

# ============================================
# 7. AST Security Guard
# ============================================

def ast_guard(sql):
    tree = sqlglot.parse_one(sql, read="sqlite")
    for node in tree.walk():
        if isinstance(node, (exp.Delete, exp.Insert, exp.Update, exp.Drop)):
            raise ValueError("Unsafe SQL")
    if not isinstance(tree, exp.Select):
        raise ValueError("Only SELECT allowed")
    if "limit" not in sql.lower():
        sql += " LIMIT 50"
    return sql

# ============================================
# 8. LangGraph State
# ============================================

class State(TypedDict):
    question: str
    plan: str
    sql: str
    result: str
    valid: bool

# ============================================
# 9. LangGraph Nodes
# ============================================

def memory_node(state):
    cached = retrieve_memory(state["question"])
    if cached:
        state["sql"] = cached
    return state

def planner_node(state):
    state["plan"] = planner_chain.run(state["question"])
    return state

def sql_node(state):
    if "sql" not in state:
        state["sql"] = toolkit.get_tools()[1].run(
            f"Plan:\n{state['plan']}\nGenerate SQL."
        )
    return state

def explain_node(state):
    plan = explain(state["sql"])
    if expensive(plan):
        state["sql"] += " LIMIT 20"
    return state

def security_node(state):
    state["sql"] = ast_guard(state["sql"])
    return state

def execute_node(state):
    state["result"] = db.run(state["sql"])
    return state

def validate_node(state):
    verdict = validator_chain.run(
        question=state["question"],
        sql=state["sql"],
        result=state["result"]
    )
    state["valid"] = "VALID" in verdict
    if state["valid"]:
        save_memory(state["question"], state["sql"])
    return state

# ============================================
# 10. Build LangGraph
# ============================================

graph = StateGraph(State)

graph.add_node("memory", memory_node)
graph.add_node("planner", planner_node)
graph.add_node("sql", sql_node)
graph.add_node("explain", explain_node)
graph.add_node("security", security_node)
graph.add_node("execute", execute_node)
graph.add_node("validate", validate_node)

graph.set_entry_point("memory")
graph.add_edge("memory", "planner")
graph.add_edge("planner", "sql")
graph.add_edge("sql", "explain")
graph.add_edge("explain", "security")
graph.add_edge("security", "execute")
graph.add_edge("execute", "validate")

graph.add_conditional_edges(
    "validate",
    lambda s: "planner" if not s["valid"] else "__end__"
)

app = graph.compile()

# ============================================
# 11. Run Demo
# ============================================

if __name__ == "__main__":
    init_db()

    q = "查询所有在 New York 的客户以及他们各自的订单总额是多少？"
    result = app.invoke({"question": q})

    print("\n=== FINAL ANSWER ===")
    print(result["result"])
