from plugins.detection import DetectionPlugin


class HistoryDriftDetector(DetectionPlugin):
    def detect(self, question, sql, result, context):
        history = context.get("history_results", [])

        if not history or not result:
            return {
                "name": "HistoryDrift",
                "anomaly": False,
                "reason": ""
            }

        if result != history[-1]:
            return {
                "name": "HistoryDrift",
                "anomaly": True,
                "reason": "当前结果与最近历史结果存在差异"
            }

        return {
            "name": "HistoryDrift",
            "anomaly": False,
            "reason": ""
        }
