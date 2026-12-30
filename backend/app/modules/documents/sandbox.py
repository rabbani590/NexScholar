"""Run the research engine on user files in a separate, limited process.

Parsers of PDF and Office files are the most exposed part of the application. They run without the server's secrets, in an empty
temporary folder, with limits on memory, CPU time and file size, and are killed when they take too long.
"""  # noqa: E501

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from app.config import settings

from .config import research_settings
from .errors import ResearchError, from_engine

WORKER = Path(__file__).with_name("engine_worker.py")
_slots: dict = {}


@dataclass
class EngineResult:
    result: dict
    files: dict[str, bytes] = field(default_factory=dict)


def _slot() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    if loop not in _slots:
        for old in [x for x in _slots if x.is_closed()]:
            del _slots[old]
        _slots[loop] = asyncio.Semaphore(research_settings().sandbox_parallel)
    return _slots[loop]


def storable(obj):
    """PostgreSQL refuses NUL characters and lone surrogates, which damaged documents can hold."""
    if isinstance(obj, str):
        return obj.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")
    if isinstance(obj, dict):
        return {storable(k): storable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [storable(v) for v in obj]
    return obj


def _kill(proc) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


async def run_engine(
    op: str, args: dict | None = None, files: dict[str, bytes] | None = None, timeout: int | None = None
) -> EngineResult:
    """Run one operation of engine_worker.py. `files` are placed in its folder under the given names; new files under out/ are returned."""  # noqa: E501
    cfg = research_settings()
    timeout = timeout or cfg.sandbox_timeout_s
    async with _slot():
        with tempfile.TemporaryDirectory(prefix="nx-engine-") as tmp:
            work = Path(tmp)
            (work / "in").mkdir()
            (work / "out").mkdir()
            for name, data in (files or {}).items():
                target = (work / "in" / name).resolve()
                if (work / "in").resolve() not in target.parents:
                    raise ValueError("bad file name")
                target.parent.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(target.write_bytes, data)
            job = {
                "engine": str(cfg.engine_path()),
                "op": op,
                "args": args or {},
                "memory_mb": cfg.sandbox_memory_mb,
                "cpu_s": timeout,
            }
            env = {
                k: v
                for k, v in os.environ.items()
                if k in ("PATH", "LANG", "LC_ALL", "TESSDATA_PREFIX", "SYSTEMROOT")
            }
            env |= {
                "HOME": tmp,
                "TMPDIR": tmp,
                "MPLCONFIGDIR": tmp,
                "PHDRI_ALLOWED_ROOTS": str(work.resolve()),
                "PHDRI_OFFLINE": "1",
                "PHDRI_MAX_FILE_MB": str(settings.max_upload_mb),
                "OPENBLAS_NUM_THREADS": "1",
                "OMP_NUM_THREADS": "1",
                "MPLBACKEND": "Agg",
            }
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                str(WORKER),
                cwd=tmp,
                env=env,
                start_new_session=True,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                _, err = await asyncio.wait_for(proc.communicate(json.dumps(job).encode()), timeout)
            except TimeoutError as exc:
                _kill(proc)
                await proc.wait()
                raise ResearchError(
                    "engine_timeout",
                    f"The work took longer than {timeout} seconds and was stopped.",
                    {"hint": "Use a smaller file or fewer items."},
                ) from exc
            except asyncio.CancelledError:
                _kill(proc)
                raise
            reply = work / "reply.json"
            if not reply.exists():
                raise ResearchError(
                    "engine_failed",
                    "The research engine stopped before it finished. The file may be damaged or need too much memory.",  # noqa: E501
                    {
                        "exit_code": proc.returncode,
                        "kind": (err.decode(errors="replace").strip().splitlines() or [""])[-1][:120],
                    },
                )
            answer = storable(json.loads(await asyncio.to_thread(reply.read_text, "utf-8")))
            if "error" in answer:
                raise from_engine(answer["error"])
            made = {
                p.relative_to(work / "out").as_posix(): await asyncio.to_thread(p.read_bytes)
                for p in sorted((work / "out").rglob("*"))
                if p.is_file() and not p.is_symlink()
            }
            return EngineResult(answer["result"], made)
