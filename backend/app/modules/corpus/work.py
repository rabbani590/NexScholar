"""Reading a collection in the background."""

import uuid

from app.modules.jobs.service import handler

from . import service


@handler("corpus.read")
async def read(ctx):
    return await service.read_collection(ctx, uuid.UUID(ctx.params["collection_id"]), ctx.params["ai"], ctx.params["again"])
