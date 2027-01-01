import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.core.config import settings
from app.database.connection import db

logger = logging.getLogger("services.task_queue")


class TaskQueueService:
    """
    Persistent background task tracker with optional Redis queue publishing.
    """

    def __init__(self) -> None:
        self.redis_url = settings.REDIS_URL
        self._redis_client = None

    def _get_redis(self):
        if not self.redis_url:
            return None
        if self._redis_client is None:
            try:
                import redis  # optional runtime dependency
                self._redis_client = redis.Redis.from_url(self.redis_url, decode_responses=True)
            except Exception as exc:
                logger.warning(f"Redis client unavailable: {exc}")
                return None
        return self._redis_client

    async def create_task(
        self,
        user_id: str,
        task_type: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        task_id = f"task_{uuid.uuid4().hex[:16]}"
        doc = {
            "task_id": task_id,
            "user_id": user_id,
            "task_type": task_type,
            "status": "queued",
            "result": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
        await db.tasks.insert_one(doc)
        doc.pop("_id", None)

        redis_client = self._get_redis()
        if redis_client is not None:
            try:
                redis_client.rpush(
                    "careerlens:tasks",
                    json.dumps({"task_id": task_id, "user_id": user_id, "task_type": task_type, "payload": payload or {}}),
                )
            except Exception as exc:
                logger.warning(f"Failed to push task {task_id} to Redis: {exc}")

        return doc

    async def mark_processing(self, task_id: str) -> None:
        await db.tasks.update_one(
            {"task_id": task_id},
            {"$set": {"status": "processing", "updated_at": datetime.now(timezone.utc).isoformat()}},
        )

    async def mark_completed(self, task_id: str, result: Dict[str, Any]) -> None:
        await db.tasks.update_one(
            {"task_id": task_id},
            {
                "$set": {
                    "status": "completed",
                    "result": result,
                    "error": None,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            },
        )

    async def mark_failed(self, task_id: str, error: str) -> None:
        await db.tasks.update_one(
            {"task_id": task_id},
            {
                "$set": {
                    "status": "failed",
                    "error": error,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            },
        )

    async def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        doc = await db.tasks.find_one({"task_id": task_id})
        if doc:
            doc.pop("_id", None)
        return doc


task_queue = TaskQueueService()
