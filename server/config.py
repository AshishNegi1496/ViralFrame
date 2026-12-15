"""Runtime configuration (environment variables, sensible local defaults)."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path


def _dirs(value: str) -> list[Path]:
    return [Path(p).expanduser().resolve() for p in value.split(os.pathsep) if p.strip()]


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("SHORTS_DATA", "./data")).resolve())
    host: str = os.getenv("SHORTS_HOST", "0.0.0.0")      # configurable interface
    port: int = int(os.getenv("SHORTS_PORT", "8443"))
    max_upload_mb: int = int(os.getenv("SHORTS_MAX_UPLOAD_MB", "4096"))
    chunk_mb: int = int(os.getenv("SHORTS_CHUNK_MB", "4"))
    # PC folders that may be indexed/browsed. Nothing outside these (or uploads) is ever served.
    library_dirs: list[Path] = field(default_factory=lambda: _dirs(os.getenv("SHORTS_LIBRARY_DIRS", "")))
    pairing_ttl_s: int = int(os.getenv("SHORTS_PAIRING_TTL", "300"))
    # Optional local LLM (Ollama) for command interpretation; rules are used if unset/failing.
    ollama_url: str = os.getenv("SHORTS_OLLAMA_URL", "")
    ollama_model: str = os.getenv("SHORTS_OLLAMA_MODEL", "llama3.1")
    # "package.module:ClassName" of the real pipeline; default is the simulated one.
    pipeline: str = os.getenv("SHORTS_PIPELINE", "server.pipeline:SimulatedPipeline")

    def __post_init__(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        for sub in ("uploads", "tmp", "thumbs", "outputs"):
            (self.data_dir / sub).mkdir(exist_ok=True)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "remote.db"
