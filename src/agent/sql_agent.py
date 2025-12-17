from langchain_openai import ChatOpenAI
from langchain.sql_database import SQLDatabase
from langchain_community.agent_toolkits import SQLDatabaseToolkit
from langchain.agents import create_sql_agent


def build_sql_agent(db: SQLDatabase):
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0
    )

    toolkit = SQLDatabaseToolkit(db=db, llm=llm)

    prefix = """
你是一名专业的 SQL 数据分析师。

规则：
- 只能生成 SELECT
- 禁止 DELETE / UPDATE / DROP
- 必须使用 LIMIT

示例：
SELECT city, COUNT(*) FROM customers GROUP BY city LIMIT 10;
"""

    return create_sql_agent(
        llm=llm,
        toolkit=toolkit,
        verbose=True,
        handle_parsing_errors=True,
        prefix=prefix
    )
