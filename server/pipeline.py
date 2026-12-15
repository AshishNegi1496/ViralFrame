"""Boundary between phone connectivity and AI/rendering.

The remote layer only knows `Pipeline.run(ctx)`. Implement this protocol around the real
LLM / TTS / FFmpeg stack and point SHORTS_PIPELINE=package.module:Class at it.
`SimulatedPipeline` exercises every stage so the whole phone flow can be tested end to end.
"""
from __future__ import annotations
import shutil, subprocess, time
from pathlib import Path
from typing import Callable, Protocol


class Cancelled(Exception):
    pass


class PipelineContext:
    def __init__(self, job_id: str, params: dict, media: list[dict], out_path: Path,
                 report: Callable, cancelled: Callable[[], bool]):
        self.job_id, self.params, self.media, self.out_path = job_id, params, media, out_path
        self._report, self._cancelled = report, cancelled

    def report(self, stage: str, progress: float | None = None, message: str = "", **extra):
        """progress: 0..1 for the stage when measurable, else None."""
        self.check_cancel()
        self._report(stage, progress, message, extra)

    def check_cancel(self):
        if self._cancelled():
            raise Cancelled()


class Pipeline(Protocol):
    def run(self, ctx: PipelineContext) -> Path | None: ...


STAGES = ["planning", "story", "voiceover", "rendering"]


class SimulatedPipeline:
    """Stand-in: fake story/voice/render progress; real tiny MP4 only if ffmpeg exists."""

    def run(self, ctx: PipelineContext) -> Path | None:
        p, rev = ctx.params, ctx.params.get("revision") or {}
        dur = int(p.get("duration_s", 30))
        ctx.report("planning", 0.0, f"Selecting from {len(ctx.media)} media files")
        time.sleep(0.4)
        ctx.report("planning", 1.0, "Media selected", selected=[m["id"] for m in ctx.media])
        tone = rev.get("tone") or "cinematic"
        story = (f"[{tone}] Hook: a moment you won't forget. "
                 f"Middle: {len(ctx.media)} clips woven into a {dur}s story in {p.get('language','en')}. "
                 f"Ending: {'a new, regenerated ending' if rev.get('regenerate') == 'ending' else 'a quiet, memorable close'}.")
        ctx.report("story", 0.5, "Writing story")
        time.sleep(0.4)
        per = max(1, dur // max(1, min(len(ctx.media), 8)))
        timeline = [{"start": i * per, "end": min(dur, (i + 1) * per), "media": m["name"],
                     "narration": f"Scene {i+1} narration"} for i, m in enumerate(ctx.media[:8])]
        ctx.report("story", 1.0, "Story ready", story=story, timeline=timeline)
        for i in range(10):
            ctx.report("voiceover", (i + 1) / 10, f"Voice: {(p.get('voice') or {}).get('name') or (p.get('voice') or {}).get('gender') or 'default'}")
            time.sleep(0.15)
        for i in range(20):
            ctx.report("rendering", (i + 1) / 20, "FFmpeg encoding")
            time.sleep(0.15)
        ff = shutil.which("ffmpeg")
        if not ff:
            ctx.report("rendering", 1.0, "ffmpeg not installed: no video file produced (simulation)")
            return None
        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"color=c=0x203040:s=540x960:d={min(dur,5)}:r=24", "-pix_fmt", "yuv420p", str(ctx.out_path)],
                       check=True, timeout=60)
        return ctx.out_path
