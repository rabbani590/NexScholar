"""Manual run: python -m app.modules.billing.reconcile"""

import asyncio

from app.modules.billing.tasks import _run

if __name__ == "__main__":
    print(asyncio.run(_run()))
