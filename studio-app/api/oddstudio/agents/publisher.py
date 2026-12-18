"""Publishing metadata. Credits are appended by code, so whoever writes the text cannot drop a required attribution."""
from __future__ import annotations

from ..models import Project, Render


def compose(project: Project, render: Render | None, *, title: str = "", description: str = "",
            hashtags: list[str] | None = None, thumbnail_text: str = "") -> dict:
    narration = " ".join(s["narration"] for s in project.script.get("scenes", []))
    title = title.strip() or project.script.get("title") or project.title
    tags = ["#" + t.lstrip("#").replace(" ", "") for t in (hashtags or ["#shorts", "#truestories"]) if t.strip("# ")][:8]
    body = [(description.strip() or narration[:300]), " ".join(tags)]
    if narration.strip():
        body.append("Narration uses an AI-generated voice.")
    if render and render.credits:
        body.append("Footage and audio credits:\n" + render.credits)
    if render and render.share_alike:
        body.append("This video is offered under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/).")
    return {"title": title[:100], "description": "\n\n".join(body)[:5000], "hashtags": tags,
            "thumbnail_text": (thumbnail_text.strip() or title)[:60]}
