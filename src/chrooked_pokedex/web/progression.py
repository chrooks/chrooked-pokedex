"""Serve committed progression maps read-only (#144 M2).

A map lives at ``ruleset/targets/<slug>/progression/progression.json`` with its
region image beside it as ``region.png``; an extractor on the machine that has
the game writes both and they ship through git. The map is keyed by namespace,
not by registered Target, so a server with no Target for that game (hestia)
still lists and serves it. A registered Target with that namespace only adds a
``target_id`` the UI can use for its backdrop.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

import yaml

from ..progression import validate
from .targets import Target

PROGRESSION_DIR = "progression"
MAP_FILE = "progression.json"
REGION_FILE = "region.png"
# Slugs are committed folder names; anything else is rejected before a path is
# built from it, so a slug can never climb out of ruleset/targets/.
SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class ProgressionError(Exception):
    """A map lookup failure carrying the HTTP status the route should answer."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _namespace_root(ruleset_dir: Path) -> Path:
    return Path(ruleset_dir) / "targets"


def check_slug(slug: str) -> str:
    if not SLUG_PATTERN.match(slug or ""):
        raise ProgressionError(
            422, f"Map slug {slug!r} is invalid: use lowercase letters, digits, and '-'."
        )
    return slug


def _meta(namespace_dir: Path) -> dict[str, Any]:
    path = namespace_dir / "meta.yaml"
    if not path.is_file():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else {}


def list_maps(ruleset_dir: Path, targets: Iterable[Target]) -> list[dict[str, Any]]:
    """Every namespace carrying a progression map: ``{slug, label, engine, target_id}``.

    ``target_id`` is the first registered Target bound to that namespace, else
    None. Sorted by slug so the list is stable.
    """
    root = _namespace_root(ruleset_dir)
    if not root.is_dir():
        return []
    targets = list(targets)
    out: list[dict[str, Any]] = []
    for ns in sorted(p for p in root.iterdir() if p.is_dir()):
        if not SLUG_PATTERN.match(ns.name) or not (ns / PROGRESSION_DIR / MAP_FILE).is_file():
            continue
        meta = _meta(ns)
        target_id = next((t.id for t in targets if t.namespace == ns.name), None)
        out.append(
            {
                "slug": ns.name,
                "label": str(meta.get("label") or ns.name),
                "engine": meta.get("engine"),
                "target_id": target_id,
            }
        )
    return out


def map_dir(ruleset_dir: Path, slug: str) -> Path:
    return _namespace_root(ruleset_dir) / check_slug(slug) / PROGRESSION_DIR


def load_map(ruleset_dir: Path, slug: str) -> dict[str, Any]:
    """The validated map for ``slug``; 404 when absent, unreadable, or off-Contract."""
    path = map_dir(ruleset_dir, slug) / MAP_FILE
    if not path.is_file():
        raise ProgressionError(404, f"No progression map for {slug!r}.")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProgressionError(404, f"The progression map for {slug!r} is unreadable: {error}")
    problems = validate(raw)
    if problems:
        shown = "; ".join(problems[:5])
        more = f" (+{len(problems) - 5} more)" if len(problems) > 5 else ""
        raise ProgressionError(
            404, f"The progression map for {slug!r} fails the Contract: {shown}{more}"
        )
    return raw


def region_path(ruleset_dir: Path, slug: str) -> Path:
    path = map_dir(ruleset_dir, slug) / REGION_FILE
    if not path.is_file():
        raise ProgressionError(404, f"No region image for {slug!r}.")
    return path
