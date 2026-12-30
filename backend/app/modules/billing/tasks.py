import asyncio

from app.celery_app import celery
from app.db import SessionLocal, engine
from app.modules.billing.service import reconcile


async def _run() -> dict[str, int]:
    from app.modules.registry import import_all_models

    import_all_models()
    try:
        async with SessionLocal() as session:
            return await reconcile(session)
    finally:
        await engine.dispose()  # pooled connections belong to this event loop


@celery.task(name="billing.reconcile")
def reconcile_subscriptions() -> dict[str, int]:
    return asyncio.run(_run())


celery.conf.beat_schedule = {
    **(celery.conf.beat_schedule or {}),
    "billing-reconcile": {"task": "billing.reconcile", "schedule": 3600.0},
}
