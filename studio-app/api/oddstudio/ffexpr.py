"""FFmpeg expressions that stay shallow however many pieces they have.

FFmpeg's expression parser refuses a tree deeper than 100 levels (MAX_DEPTH in libavutil/eval.c, in the newer builds the
server runs). A plain "a+b+c+..." or a chain of nested if() adds one level per piece, so a long clip with many shots made
the render fail with "Invalid argument". These helpers pair the pieces up instead, so the depth grows with log2 of the count.
"""


def total(terms: list[str], empty: str = "0") -> str:
    """The sum of `terms`, grouped in balanced pairs: depth about log2(len(terms)) instead of len(terms)."""
    terms = [t for t in terms if t]
    if not terms:
        return empty
    while len(terms) > 1:
        terms = [f"({a}+{b})" for a, b in zip(terms[::2], terms[1::2])] + (terms[-1:] if len(terms) % 2 else [])
    return terms[0]


def steps(first: float, changes: list[tuple[float, float]], digits: int = 3) -> str:
    """A value that starts at `first` and becomes `value` from each `at` on (changes sorted by time), as a balanced sum of
    jumps rather than a chain of nested if()."""
    if not changes:
        return f"{first:.{digits}f}"
    first = round(first, digits)
    jumps, before = [], first
    for at, value in changes:      # rounded first, so the jumps add up to exactly the value shown at each step
        value = round(value, digits)
        if value != before:
            jumps.append(f"gte(t,{at:.3f})*({value - before:.{digits}f})")
        before = value
    return total([f"{first:.{digits}f}", *jumps])
