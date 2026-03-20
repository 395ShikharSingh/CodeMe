"""
LogsManager — publishes log/result messages to Redis pub/sub.
Replaces apps/worker/src/lib/logsManager.ts.
"""
import json
import time
from redis.asyncio import Redis


class LogsManager:
    def __init__(self, pub_sub: Redis, submission_id: str):
        self.pub_sub = pub_sub
        self.submission_id = submission_id

    async def add_log(self, message: str, log_type: str = "log"):
        payload = json.dumps({
            "type": log_type,
            "data": {
                "type": log_type,
                "message": message,
                "timestamp": int(time.time() * 1000),
            }
        })
        await self.pub_sub.publish(self.submission_id, payload)

    async def publish_result(self, result: dict):
        """
        Publishes the final test result so both the backend (score calculator)
        and the SSE router (browser stream) receive it.
        """
        inner = json.dumps({
            "type": "result",
            "message": json.dumps(result),
            "timestamp": int(time.time() * 1000),
        })
        payload = json.dumps({"type": "result", "data": json.loads(inner)})
        await self.pub_sub.publish(self.submission_id, payload)
