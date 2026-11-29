"""Stories for the code engine. Each module exposes build() -> a story dict (see video1_perfectionist.py)."""
STORIES = {"video1_perfectionist": "Video 1: Perfectionist vs Consistency (two panels, 32 s)"}


def load(name: str) -> dict:
    if name not in STORIES:
        raise KeyError(f"unknown story {name!r}; known: {', '.join(STORIES)}")
    import importlib
    return importlib.import_module(f"{__name__}.{name}").build()
