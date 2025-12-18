from abc import ABC, abstractmethod
from typing import Any, Dict


class DetectionPlugin(ABC):
    """
    异常检测插件（只检测，不行动）
    """

    @abstractmethod
    def detect(
        self,
        question: str,
        sql: str,
        result: Any,
        context: Dict
    ) -> Dict:
        """
        返回检测结果：
        {
          "name": 插件名,
          "anomaly": True / False,
          "reason": str
        }
        """
        pass
