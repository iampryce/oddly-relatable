"""Hand-keyframed stories (Python modules with build(set_name) -> scene). Only Video 1's v6 port lives here, as the
pixel regression test; every new story is story JSON (see compiler.py and stories/json/)."""
STORIES = {"video1_perfectionist": "Video 1: Perfectionist vs Consistency (hand-keyframed v6 port, two panels, 32 s)"}


def load(name: str, set_name: str | None = None) -> dict:
    if name not in STORIES:
        raise KeyError(f"unknown story {name!r}; known: {', '.join(STORIES)}")
    import importlib
    mod = importlib.import_module(f"{__name__}.{name}")
    return mod.build(set_name) if set_name else mod.build()
