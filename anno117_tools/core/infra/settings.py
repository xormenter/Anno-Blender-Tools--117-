from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    game_dir: Path | None
    cache_dir: Path
    worker_count: int = 2
    texture_quality: int = 0  # 0 = high (_0.dds)
    texconv_path: Path | None = None
    log_level: str = "INFO"
    build_previews: bool = True
    preview_engine: str = "EEVEE"  # "EEVEE" or "WORKBENCH"
