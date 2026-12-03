from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

from .models import Profile

SUBDIRS = ("jobs", "runs", "approvals")


def resolve_data_dir(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    override = env.get("CAREER_HUNTER_DATA")
    return Path(override) if override else Path.home() / ".career-hunter"


def ensure_layout(root: Path) -> None:
    for name in SUBDIRS:
        (root / name).mkdir(parents=True, exist_ok=True)


def load_profile(root: Path) -> Profile:
    return Profile.from_dict(json.loads((root / "profile.json").read_text(encoding="utf-8")))


def save_profile(root: Path, profile: Profile) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "profile.json").write_text(
        json.dumps(profile.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
