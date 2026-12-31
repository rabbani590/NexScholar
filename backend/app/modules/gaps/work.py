import uuid

from sqlalchemy import select

from app.errors import AppError
from app.modules.corpus import service as corpus
from app.modules.jobs.service import handler

from . import service
from .models import GapAnalysis


@handler("gaps.analyse")
async def analyse(ctx):
    p, analysis_id = ctx.params, uuid.UUID(ctx.params["analysis_id"])
    async with ctx.session() as s:
        a = await s.get(GapAnalysis, analysis_id)
        col_id, n = a.collection_id, len(await corpus.members(s, a.collection_id))
    done = await corpus.read_collection(ctx, col_id, p["ai"], of=n + 2)
    notes = [f"{x['title']}: {x['message']}" for x in done["failures"]]
    if done["no_text"]:
        notes.append(f"{done['no_text']} papers have neither a file nor an abstract and were left out.")
    await ctx.progress(n, n + 2, "Comparing papers")
    async with ctx.session() as s:
        a, rows, log = await service.load(s, analysis_id)
    if sum(bool(r["profile"]) for r in rows) < service.MIN_PAPERS:
        raise AppError(422, "too_few_papers", f"At least {service.MIN_PAPERS} papers with a text or an abstract are needed.")
    found = await service.compute(rows, a, log)
    ideas = None
    async with ctx.session() as s:  # the computed part is kept even if the AI part fails
        a = await s.scalar(select(GapAnalysis).where(GapAnalysis.id == analysis_id).with_for_update())
        a.notes = notes
        await service.store(s, a, found)
        await s.commit()
    if p["ai"]:
        await ctx.progress(n + 1, n + 2, "Proposing hypotheses")
        ideas, lost = await service.hypotheses(ctx, rows, a, found)
        if lost:
            notes = [*notes, f"{lost} AI proposals were thrown away because their passages are not in the papers."]
        async with ctx.session() as s:
            a = await s.scalar(select(GapAnalysis).where(GapAnalysis.id == analysis_id).with_for_update())
            a.notes = notes
            await service.store_hypotheses(s, a, ideas)
            await s.commit()
    return {"observations": len(found["gaps"]), "hypotheses": len(ideas or [])}
