"""Style locks (owner 2026-12-01): a lock is DATA, a JSON file in style_locks/, that says what is fixed about a studio's drawing
style, which few features tell characters apart, and the text of every art prompt. This module is only the loader, the validator
and the prompt formatter: a new lock (Cinematic, Kids ...) is a new JSON file with no code change.

  load(id)                 the lock (cached); KeyError when there is none
  apply_defaults(spec, l)  a character spec with the fixed fields filled in (a character that names no skin tone gets the locked one)
  check(spec, l)           flags for everything in a character spec that breaks the lock
  features(spec, l)        which of the lock's distinguishing features the spec has
  prompt(l, role, ...)     the art prompt for a full body or a head, built from the lock's own text

Field rules: {"field": "top.colour", "equals": "#FFFFFF"} (dotted path into the character spec). Feature rules count how many
of the lock's `choose.features` a character has (between min and max)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

DIR = Path(__file__).resolve().parent / "style_locks"
_cache: dict = {}


def ids(folder: Path | None = None) -> list[str]:
    return sorted(p.stem for p in (folder or DIR).glob("*.json"))


def load(lock_id: str, folder: Path | None = None) -> dict:
    key = (str(folder or DIR), lock_id)
    if key not in _cache:
        path = (folder or DIR) / f"{lock_id}.json"
        if not path.is_file():
            raise KeyError(f"unknown style lock {lock_id!r}; known: {', '.join(ids(folder)) or 'none'}")
        _cache[key] = json.loads(path.read_text())
    return _cache[key]


def _get(spec: dict, dotted: str):
    cur = spec
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _set(spec: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    cur = spec
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value


def apply_defaults(spec: dict, lock: dict) -> dict:
    """Fill the lock's fixed fields where the character names none (equals rules), so a bare character is on-style."""
    out = copy.deepcopy(spec)
    for r in lock.get("spec_rules", []):
        if "equals" in r and _get(out, r["field"]) in (None, ""):
            _set(out, r["field"], r["equals"])
    return out


def _norm(v):
    return v.upper() if isinstance(v, str) and v.startswith("#") else v


def _item_present(spec: dict, field: str) -> bool:
    """A colour field counts only when its item exists: headgear.colour is ignored while headgear.type is none."""
    if field.endswith(".colour"):
        return _get(spec, field[: -len(".colour")] + ".type") not in (None, "none")
    return True


def features(spec: dict, lock: dict) -> list[str]:
    have = []
    for name, f in (lock.get("choose") or {}).get("features", {}).items():
        v = _get(spec, f["field"])
        if "present_if_not" in f:
            ok = v not in (None, "", f["present_if_not"])
        elif "contains" in f:
            ok = isinstance(v, list) and f["contains"] in v
        elif "contains_other_than" in f:
            ok = isinstance(v, list) and any(a not in f["contains_other_than"] for a in v)
        else:
            ok = bool(v)
        if ok:
            have.append(name)
    return have


def check(spec: dict, lock: dict, where: str = "character") -> list[dict]:
    """Flags ({field, value, message}) for what breaks the lock; [] when the character is on-style."""
    flags = []
    for r in lock.get("spec_rules", []):
        v = _get(spec, r["field"]) if "field" in r else None
        if "accent" in r:
            neutral = {_norm(x) for x in r.get("neutral", [])}
            colours = {_norm(_get(spec, f)) for f in r["accent"] if _get(spec, f) and _item_present(spec, f)} - neutral
            if len(colours) > r["max_colours"]:
                flags.append({"field": f"{where}", "value": sorted(colours), "message": (
                    f"{where}: the {lock['label']} style lock allows {r['max_colours']} accent colour ({r.get('why', '')}); "
                    f"this one has {len(colours)}: {', '.join(sorted(colours))}")})
            continue
        if "equals" in r and _norm(v) != _norm(r["equals"]):
            flags.append({"field": f"{where}.{r['field']}", "value": v, "message": (
                f"{where}.{r['field']}: the {lock['label']} style lock needs {r['equals']!r} here ({r.get('why', 'fixed by the style')}), "
                f"not {v!r}")})
        if "one_of" in r and _norm(v) not in [_norm(x) for x in r["one_of"]]:
            flags.append({"field": f"{where}.{r['field']}", "value": v, "message": (
                f"{where}.{r['field']}: the {lock['label']} style lock allows only {', '.join(map(str, r['one_of']))} here, not {v!r}")})
    ch = lock.get("choose")
    if ch:
        have = features(spec, lock)
        if not ch["min"] <= len(have) <= ch["max"]:
            names = ", ".join(f["text"] for f in ch["features"].values())
            flags.append({"field": where, "value": have, "message": (
                f"{where}: the {lock['label']} style lock gives each character {ch['min']} to {ch['max']} distinguishing features "
                f"(from: {names}); this one has {len(have)}: {', '.join(have) or 'none'}")})
    return flags


def prompt(lock: dict, role: str, *, character: str = "", expression: str = "") -> str:
    """The art prompt for a role the lock defines ('head' in the stickman lock: the code draws the body), from the lock's own text. `character` is the one description of this
    character's distinguishing features (what the story or the owner wrote), `expression` the head's expression word."""
    p = lock["prompt"]
    return p[role].format(**lock["fixed"], style=p["style"], negative=p["negative"], character=character, expression=expression)


def master_path(lock: dict, folder: Path | None = None) -> Path:
    """The lock's style-reference image (it sits next to the lock file)."""
    return (folder or DIR) / lock["master"]


def expressions(lock: dict) -> list[str]:
    return list(lock.get("expressions", {}))


def emotion_for(lock: dict, emotion: str) -> str | None:
    """The first expression head that serves this emotion of the emotion registry (None when no head does)."""
    return next((e for e, ems in lock.get("expressions", {}).items() if emotion in ems), None)
