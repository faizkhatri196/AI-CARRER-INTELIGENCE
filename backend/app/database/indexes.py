import logging
from typing import Any

logger = logging.getLogger("database.indexes")


async def ensure_indexes(db_wrapper: Any) -> None:
    """
    Create production MongoDB indexes idempotently on startup.
    No-op when running in explicit local JSON test/dev mode.
    """
    if getattr(db_wrapper, "use_local", True) or getattr(db_wrapper, "mongo_db", None) is None:
        return

    mdb = db_wrapper.mongo_db
    try:
        await mdb["users"].create_index("email", unique=True)
        await mdb["candidate_profiles"].create_index("user_id", unique=True)
        await mdb["resume_versions"].create_index([("user_id", 1), ("created_at", -1)])
        await mdb["resume_versions"].create_index("resume_id", unique=True)
        await mdb["resume_extractions"].create_index([("user_id", 1), ("resume_id", 1)], unique=True)
        await mdb["consent_records"].create_index([("user_id", 1), ("consent_type", 1), ("created_at", -1)])
        await mdb["applications"].create_index([("user_id", 1), ("updated_at", -1)])
        await mdb["tasks"].create_index("task_id", unique=True)
        await mdb["tasks"].create_index([("user_id", 1), ("created_at", -1)])
        await mdb["job_listings"].create_index([("provider", 1), ("external_id", 1)], unique=True, sparse=True)
        logger.info("MongoDB production indexes verified.")
    except Exception as exc:
        logger.warning(f"Failed to create one or more MongoDB indexes: {exc}")
