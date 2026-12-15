"""Real local pipeline for a Windows PC: Ollama (story) -> Windows SAPI (voice) -> FFmpeg (render).

Everything runs on this machine. Only FFmpeg is required; if Ollama isn't running the story falls back to a
simple template, and if SAPI isn't available the video is rendered without narration.
"""
from __future__ import annotations
import json, os, re, shutil, subprocess, tempfile, wave
from pathlib import Path
import httpx
from PIL import Image, ImageFilter, ImageStat
from .pipeline import Cancelled, PipelineContext

W, H, FPS = 720, 1280, 25            # small + fast; raise for final quality
MAX_SCENES = 6
OLLAMA = os.getenv("SHORTS_OLLAMA_URL") or "http://localhost:11434"
MODEL = os.getenv("SHORTS_OLLAMA_MODEL", "llama3.2:3b")
NOWIN = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def find_ffmpeg() -> str | None:
    p = shutil.which("ffmpeg")
    if p:
        return p
    base = Path(os.getenv("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"      # winget installs here
    for f in base.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"):
        return str(f)
    return None


def blur_score(path: str) -> float:
    """Variance of an edge map: low = blurry. Cheap, Pillow only."""
    try:
        with Image.open(path) as im:
            im = im.convert("L"); im.thumbnail((400, 400))
            return ImageStat.Stat(im.filter(ImageFilter.FIND_EDGES)).var[0]
    except Exception:
        return 1e9


def clean_line(x) -> str:
    """Make an LLM line safe to speak and show: drop timestamps, 'Narrator:' / 'Scene 2:' labels, brackets, quotes."""
    if isinstance(x, dict):
        x = next((v for v in x.values() if isinstance(v, str)), "")
    t = str(x)
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", t)
    t = re.sub(r"\b\d{1,2}:\d{2}\b(\s*[-–]\s*\d{1,2}:\d{2})?", " ", t)
    t = re.sub(r"(?i)\b(scene|shot)\s*\d+\s*[:.-]?", " ", t)
    t = re.sub(r"(?i)\b(narrator|voice[- ]?over|vo|hook)\s*:", " ", t)
    t = re.sub(r"[\"*_#`]+", "", t)
    t = re.sub(r"\s+", " ", t).strip(" -–:,")
    return t if len(t) >= 8 else ""


class RealPipeline:
    def __init__(self):
        self.ff = find_ffmpeg()

    # ---------------------------------------------------------------- story
    def _story(self, ctx: PipelineContext, n: int) -> tuple[str, list[str]]:
        p, rev = ctx.params, ctx.params.get("revision") or {}
        tone = rev.get("tone") or p.get("style") or "cinematic"
        want = f" Rewrite only the ending so it differs from before." if rev.get("regenerate") == "ending" else ""
        prompt = (f"Write a {p.get('duration_s', 30)}-second vertical social video script, tone: {tone}, language: {p.get('language', 'en')}.\n"
                  f"Brief from the user: {p.get('prompt', '')[:600]}\n"
                  f"Exactly {n} scenes. Scene 1 is a strong hook. Each narration line is ONE short sentence (max 14 words).{want}\n"
                  'Reply with JSON only: {"title": str, "scenes": [str, ...]}')
        for attempt, temp in enumerate((0.2 + 0.5 * float(p.get("randomness", 0.5)), 0.2)):   # retry once, calmer
            try:
                r = httpx.post(f"{OLLAMA.rstrip('/')}/api/generate", timeout=120, json={
                    "model": MODEL, "prompt": prompt, "format": "json", "stream": False, "options": {"temperature": temp}})
                r.raise_for_status()
                d = json.loads(r.json()["response"])
                lines = [clean_line(x) for x in d["scenes"]]
                lines = [l for l in lines if l]
                if len(lines) >= max(1, n - 1):
                    while len(lines) < n: lines.append(lines[-1])
                    return clean_line(d.get("title", "")), lines[:n]
            except Exception:
                continue
        t = ["You won't believe how this one turns out.", "Every frame tells a piece of the story.", "It's the small details that make it special.",
             "Some moments just stay with you.", "And it only gets better from here.", "Remember this one."]
        return "", (t * 2)[:n]

    # ---------------------------------------------------------------- voice (Windows SAPI, offline)
    def _tts(self, lines: list[str], outdir: Path, voice: dict, ctx: PipelineContext) -> list[Path | None]:
        gender = {"male": "Male", "female": "Female"}.get((voice or {}).get("gender"), "NotSet")
        culture = "en-IN" if (voice or {}).get("accent") == "indian" else "en-US"
        outs: list[Path | None] = []
        for i, text in enumerate(lines):
            ctx.report("voiceover", i / len(lines), f"Voice-over {i + 1}/{len(lines)}")
            out = outdir / f"v{i}.wav"
            ps = ("Add-Type -AssemblyName System.Speech;$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                  f"try{{$s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::{gender},[System.Speech.Synthesis.VoiceAge]::NotSet,0,[Globalization.CultureInfo]::GetCultureInfo('{culture}'))}}catch{{}};"
                  "$s.Rate=0;$s.SetOutputToWaveFile($env:VF_OUT);$s.Speak($env:VF_TEXT);$s.Dispose()")
            try:
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], check=True, timeout=60, creationflags=NOWIN,
                               env={**os.environ, "VF_OUT": str(out), "VF_TEXT": text}, capture_output=True)   # text via env: no shell injection
                outs.append(out if out.exists() else None)
            except Exception:
                outs.append(None)
        ctx.report("voiceover", 1.0, "Voice-over ready")
        return outs

    @staticmethod
    def _wav_len(p: Path | None) -> float:
        try:
            with wave.open(str(p)) as w: return w.getnframes() / w.getframerate()
        except Exception:
            return 0.0

    # ---------------------------------------------------------------- ffmpeg
    def _ffmpeg(self, args: list[str], ctx: PipelineContext, cwd: Path):
        proc = subprocess.Popen([self.ff, "-y", "-loglevel", "error", *args], cwd=cwd, stderr=subprocess.PIPE, creationflags=NOWIN)
        while True:
            try:
                _, err = proc.communicate(timeout=0.5); break
            except subprocess.TimeoutExpired:
                if ctx._cancelled():
                    proc.kill(); raise Cancelled()
        if proc.returncode:
            raise RuntimeError("ffmpeg failed: " + (err or b"").decode(errors="replace")[-300:])

    def _clip(self, m: dict, dur: float, out: Path, ctx: PipelineContext, cwd: Path):
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},format=yuv420p"
        if m["kind"] == "image":      # gentle Ken Burns zoom
            frames = int(dur * FPS) + 1
            vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
                  f"zoompan=z='min(zoom+0.0009,1.15)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},setsar=1,format=yuv420p")
            args = ["-i", m["path"], "-vf", vf, "-t", f"{dur:.2f}"]
        else:
            args = ["-i", m["path"], "-t", f"{dur:.2f}", "-an", "-vf", vf]
        self._ffmpeg([*args, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", str(out)], ctx, cwd)

    @staticmethod
    def _srt(lines: list[str], durs: list[float]) -> str:
        def ts(t): return f"{int(t // 3600):02}:{int(t % 3600 // 60):02}:{int(t % 60):02},{int(t % 1 * 1000):03}"
        t, out = 0.0, []
        for i, (l, d) in enumerate(zip(lines, durs), 1):
            out.append(f"{i}\n{ts(t + 0.05)} --> {ts(t + d - 0.05)}\n{l}\n"); t += d
        return "\n".join(out)

    # ---------------------------------------------------------------- run
    def run(self, ctx: PipelineContext) -> Path | None:
        if not self.ff:
            raise RuntimeError("FFmpeg not found. Install it: winget install Gyan.FFmpeg (then restart the server).")
        p = ctx.params
        ctx.report("planning", 0.0, "Choosing media")
        media = [m for m in ctx.media if Path(m["path"]).exists()]
        if p.get("avoid_blurry"):
            sharp = [m for m in media if m["kind"] != "image" or blur_score(m["path"]) > 60]
            media = sharp if len(sharp) >= 2 else media
        if not media:
            raise RuntimeError("No usable media selected.")
        media = media[:MAX_SCENES]
        n = len(media)
        ctx.report("planning", 1.0, f"Using {n} media files", selected=[m["id"] for m in media])

        ctx.report("story", 0.2, f"Writing story with {MODEL}")
        title, lines = self._story(ctx, n)
        per = max(2.5, int(p.get("duration_s", 30)) / n)
        ctx.report("story", 1.0, "Story ready", story=(title + "\n" if title else "") + " ".join(lines),
                   timeline=[{"start": round(i * per, 1), "end": round((i + 1) * per, 1), "media": m["name"], "narration": l} for i, (m, l) in enumerate(zip(media, lines))])

        work = Path(tempfile.mkdtemp(prefix="vf_"))
        try:
            wavs = self._tts(lines, work, p.get("voice") or {}, ctx)
            durs = [max(per, self._wav_len(w) + 0.4) if w else per for w in wavs]
            clips = []
            for i, (m, d) in enumerate(zip(media, durs)):
                ctx.report("rendering", i / (n + 1), f"Rendering scene {i + 1}/{n}")
                c = work / f"c{i}.mp4"; self._clip(m, d, c, ctx, work); clips.append(c)
            ctx.report("rendering", n / (n + 1), "Assembling final video")
            (work / "list.txt").write_text("".join(f"file '{c.name}'\n" for c in clips))
            (work / "subs.srt").write_text(self._srt(lines, durs), encoding="utf-8")
            if any(wavs):   # one narration track, silence where a line failed
                for i, w in enumerate(wavs):
                    if not w: self._ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", f"{durs[i]:.2f}", str(work / f"v{i}.wav")], ctx, work)
                    else: self._ffmpeg(["-i", str(w), "-af", f"apad=pad_dur={durs[i]:.2f},atrim=0:{durs[i]:.2f},aresample=22050", "-ac", "1", str(work / f"p{i}.wav")], ctx, work)
                    if not w: (work / f"p{i}.wav").write_bytes((work / f"v{i}.wav").read_bytes())
                (work / "alist.txt").write_text("".join(f"file 'p{i}.wav'\n" for i in range(n)))
                self._ffmpeg(["-f", "concat", "-i", "alist.txt", "-c:a", "aac", "-b:a", "128k", "narration.m4a"], ctx, work)
            style = "FontName=Arial,FontSize=14,Bold=1,Outline=2,Shadow=0,MarginV=70,Alignment=2" if p.get("subtitles", True) else ""
            vf = f"subtitles=subs.srt:force_style='{style}'" if style else "null"
            final = ["-f", "concat", "-i", "list.txt"] + (["-i", "narration.m4a"] if (work / "narration.m4a").exists() else []) + \
                    ["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-shortest", "-movflags", "+faststart", "result.mp4"]
            try:
                self._ffmpeg(final, ctx, work)
            except RuntimeError:        # subtitles filter missing in this build: render without burned-in captions
                final[final.index("-vf") + 1] = "null"; self._ffmpeg(final, ctx, work)
            ctx.out_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(work / "result.mp4", ctx.out_path)
            ctx.report("rendering", 1.0, "Done")
            return ctx.out_path
        finally:
            shutil.rmtree(work, ignore_errors=True)
