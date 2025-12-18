from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage


class ResultAnalystAgent:
    """
    第二 Agent：负责“理解 SQL 执行结果”
    """

    def __init__(self):
        self.llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0
        )

    def analyze(self, question: str, sql: str, result: str) -> str:
        prompt = f"""
你是一名资深数据分析师。

用户问题：
{question}

已执行 SQL：
{sql}

查询结果：
{result}

请用清晰、业务友好的语言解释结果。
如果结果为空，请说明可能原因。
"""

        resp = self.llm.invoke([HumanMessage(content=prompt)])
        return resp.content
