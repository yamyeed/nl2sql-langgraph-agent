from typing import Optional


class SQLMemory:
    """历史 SQL 复用插件"""

    def __init__(self):
        self._memory = {}

    def lookup(self, question: str) -> Optional[str]:
        return self._memory.get(question)

    def save(self, question: str, sql: str):
        self._memory[question] = sql
