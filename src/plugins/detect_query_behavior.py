from plugins.detection import DetectionPlugin


class QueryBehaviorDetector(DetectionPlugin):
    def detect(self, question, sql, result, context):
        plan = context.get("explain_plan", "")

        if "SCAN" in plan.upper():
            return {
                "name": "QueryBehavior",
                "anomaly": True,
                "reason": "执行计划中出现全表扫描"
            }

        if sql.upper().count("JOIN") >= 3:
            return {
                "name": "QueryBehavior",
                "anomaly": True,
                "reason": "JOIN 数量异常偏多"
            }

        return {
            "name": "QueryBehavior",
            "anomaly": False,
            "reason": ""
        }
