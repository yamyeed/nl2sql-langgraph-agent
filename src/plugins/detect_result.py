from plugins.detection import DetectionPlugin


class ResultAnomalyDetector(DetectionPlugin):
    def detect(self, question, sql, result, context):
        if not result:
            return {
                "name": "ResultAnomaly",
                "anomaly": True,
                "reason": "查询结果为空"
            }

        if isinstance(result, str) and len(result) > 5000:
            return {
                "name": "ResultAnomaly",
                "anomaly": True,
                "reason": "结果体量异常偏大"
            }

        return {
            "name": "ResultAnomaly",
            "anomaly": False,
            "reason": ""
        }
