# ============================================
# NL2SQL Agent 
# ============================================

from langchain.sql_database import SQLDatabase

from agent.db import init_db, DB_PATH
from agent.graph import build_graph
from plugins.router import SingleDBRouter
from plugins.memory import SQLMemory
from plugins.detect_result import ResultAnomalyDetector
from plugins.detect_query_behavior import QueryBehaviorDetector
from plugins.detect_history_drift import HistoryDriftDetector

detectors = [
    ResultAnomalyDetector(),
    QueryBehaviorDetector(),
    HistoryDriftDetector(),
]


def main():
    init_db()

    db = SQLDatabase.from_uri(f"sqlite:///{DB_PATH}")
    print("✅ 数据库方言:", db.dialect)

    app = build_graph(
        db=db,
        router=SingleDBRouter(),   # 插件注入点
        memory=SQLMemory()
    )

    question = "查询所有在 New York 的客户以及他们各自的订单总额是多少？"

    result = app.invoke({
        "question": question,
        "sql": None,
        "result": None,
        "db_key": "default"
    })

    print("\n✅ 最终结果:")
    print(result["result"])


if __name__ == "__main__":
    main()


