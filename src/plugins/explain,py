from langchain.sql_database import SQLDatabase


def explain_cost(db: SQLDatabase, sql: str) -> bool:
    """
    使用 EXPLAIN QUERY PLAN 判断查询是否允许执行
    """
    try:
        plan = db.run(f"EXPLAIN QUERY PLAN {sql}")
        print("📊 查询执行计划:", plan)
        return True
    except Exception as e:
        print("❌ 查询计划失败:", e)
        return False
