from abc import ABC, abstractmethod


class RouterStrategy(ABC):
    """路由策略抽象接口（Strategy Pattern）"""

    @abstractmethod
    def route(self, question: str) -> str:
        pass


class SingleDBRouter(RouterStrategy):
    """默认路由：单数据库"""

    def route(self, question: str) -> str:
        return "default"
