from typing import TypedDict, Optional
import sqlglot

from langgraph.graph import StateGraph, END
from langchain.sql_database import SQLDatabase

from agent.sql_agent import build_sql_agent
from plugins.explain import explain_cost
from plugins.memory import SQLMemory
from plugins.router import RouterStrategy


class AgentState(TypedDict):
    question: str
    sql: Optional[str]
    result: Optional[str]
    analysis: Optional[str]
    detections:list
    context:dict
    db_key: str
    
from agent.analyst_agent import ResultAnalystAgent
analyst_agent = ResultAnalystAgent()

def build_graph(
    db: SQLDatabase,
    router: RouterStrategy,
    memory: SQLMemory,
    detectors: Optional[list] = None,
):
    detectors = detectors or []
    sql_agent = build_sql_agent(db)

    def router_node(state: AgentState):
        state["db_key"] = router.route(state["question"])
        return state

    def memory_node(state: AgentState):
        cached = memory.lookup(state["question"])
        if cached:
            print("♻️ 命中历史 SQL")
            state["sql"] = cached
        return state

    def sql_generate_node(state: AgentState):
        if state.get("sql"):
            return state
        resp = sql_agent.invoke({"input": state["question"]})
        state["sql"] = resp["output"]
        return state

    def sql_guard_node(state: AgentState):
        parsed = sqlglot.parse_one(state["sql"])
        if parsed.key != "select":
            raise RuntimeError("❌ 非法 SQL，仅允许 SELECT")
        return state

    def explain_node(state: AgentState):
        if not explain_cost(db, state["sql"]):
            raise RuntimeError("❌ 查询成本过高")
        return state

    def execute_node(state: AgentState):
        state["result"] = db.run(state["sql"])
        memory.save(state["question"], state["sql"])
        return state
   
    def analysis_node(state: AgentState):
        analysis = analyst_agent.analyze(
            question=state["question"],
            sql=state["sql"],
            result=state["result"]
        )
        state["analysis"] = analysis
        return state

    def detection_node(state: AgentState):
        reports = []
        for detector in detectors:
            report = detector.detect(
                question=state["question"],
                sql=state["sql"],
                result=state["result"],
                context=state.get("context", {})
            )
            reports.append(report)

        state["detections"] = reports
        return state


    graph = StateGraph(AgentState)
    graph.set_entry_point("router")

    graph.add_node("router", router_node)
    graph.add_node("memory", memory_node)
    graph.add_node("sql_generate", sql_generate_node)
    graph.add_node("sql_guard", sql_guard_node)
    graph.add_node("explain", explain_node)
    graph.add_node("execute", execute_node)
    graph.add_node("analysis", analysis_node)
    graph.add_node("detection", detection_node)
    
    graph.add_edge("router", "memory")
    graph.add_edge("memory", "sql_generate")
    graph.add_edge("sql_generate", "sql_guard")
    graph.add_edge("sql_guard", "explain")
    graph.add_edge("explain", "execute")
    graph.add_edge("execute", "analysis")
    graph.add_edge("analysis", "detection")
    graph.add_edge("detection", END)


    return graph.compile()
