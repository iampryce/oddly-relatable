"""Which approved pose sheets a story uses: the chosen character for a one-character story, else every saved character with an approved sheet,
matched to the story's names (case-insensitive). Returns what compile_story and the render job need."""
from __future__ import annotations

from . import sheet


def folder_for(saved_id: int):
    from .. import heads
    return heads.work_cast_dir() / f"sc{saved_id}" / "poses"


def names_in(story: dict) -> list:
    out = []
    for b in story.get("beats") or []:
        n = b.get("character")
        if n and n not in out:
            out.append(n)
    for c in story.get("characters") or []:
        if isinstance(c, dict) and c.get("name") and c["name"] not in out:
            out.append(c["name"])
    return out


def resolve(db, saved_id: int, story: dict):
    """(manifests, folders): `manifests` is ONE manifest (a one-character story, always the chosen character) or {name: manifest}; `folders` maps
    each character name to its pose folder. Raises LookupError(message) when the chosen character has no approved sheet."""
    from ...models import SavedCharacter
    chosen = db.get(SavedCharacter, saved_id)
    if not chosen:
        raise LookupError("character not found")
    man = sheet.approved_manifest(folder_for(saved_id))
    if man is None:
        raise LookupError(f"approve {chosen.name}'s pose sheet first (Library > Characters > Pose sheet)")
    names = names_in(story)
    if len(names) <= 1:
        return man, {(names[0] if names else chosen.name): folder_for(saved_id)}
    mans, folders = {}, {}
    for c in db.query(SavedCharacter).order_by(SavedCharacter.id).all():
        m = sheet.approved_manifest(folder_for(c.id))
        if m and c.name.lower() in [n.lower() for n in names]:
            key = next(n for n in names if n.lower() == c.name.lower())
            mans[key], folders[key] = m, folder_for(c.id)
    return mans, folders
