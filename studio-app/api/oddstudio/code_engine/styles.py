"""The style registry (owner 2026-11-29): every short picks its style; the story JSON carries "style".

  code_vector  the code-drawn look (this package): free, exact, renders now
  cutout_ai    ChatGPT-quality illustrated characters drawn in parts and animated by the code engine (planned)
  ai_video     reference images animated by an AI video provider (Pollo, Seedance) through the engine layer; not
               rendered by the code engine (that flow is separate and paid, with the cost shown first)
Only a style whose status is "ready" can be rendered by the Explainer Short flow; the others are flagged, not guessed."""
from __future__ import annotations

STYLES = {
    "code_vector": {"label": "Code-drawn vector", "status": "ready", "lock": "stickman", "renderer": "code-engine", "cost": "$0",
                    "note": "Vector characters and sets drawn and animated in code on the studio's CPU."},
    "cutout_ai": {"label": "AI cut-out characters", "status": "planned", "lock": "stickman", "renderer": "code-engine",
                  "cost": "image generation per character (shown first)",
                  "note": "ChatGPT-drawn character parts, animated by the code engine. Not built yet."},
    "ai_video": {"label": "AI video", "status": "engine_layer", "renderer": "engine layer (Pollo, Seedance)",
                 "cost": "per second (shown first)",
                 "note": "Reference images animated by a paid provider; separate flow, not the code engine."},
}


def check_style(style) -> list[dict]:
    if style not in STYLES:
        return [{"field": "style", "value": style,
                 "message": f"style {style!r} not in the style registry ({', '.join(STYLES)})"}]
    if STYLES[style]["status"] != "ready":
        return [{"field": "style", "value": style,
                 "message": f"style {style!r} is {STYLES[style]['status']}: the Explainer Short renderer draws "
                            f"'code_vector' only for now"}]
    return []


def lock_for(style) -> str | None:
    """The style lock (style_locks/<id>.json) every character of this style must follow, or None."""
    return (STYLES.get(style) or {}).get("lock")


def list_styles() -> list[dict]:
    return [{"id": k, **v} for k, v in STYLES.items()]
