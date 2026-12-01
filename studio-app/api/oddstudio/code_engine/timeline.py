"""Keyframe tracks (from anim.py, unchanged): a Track eases between keys with smoothstep; a Rig is a set of tracks.
move(t0, t1, **vals) eases each value from its value at t0 to the new one at t1; set(t, **vals) jumps at t."""


from bisect import bisect_left


def ss(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def clamp(v, a, b):
    return max(a, min(b, v))


class Track:
    def __init__(self, v):
        self.k = [(0.0, v)]

    def __call__(self, t):
        k = self.k
        i = bisect_left(k, (t,))          # first key at or after t (same result as scanning the sorted keys)
        if i == 0:
            return k[0][1]
        if i >= len(k):
            return k[-1][1]
        t0, v0 = k[i - 1]
        t1, v1 = k[i]
        if t1 <= t0:
            return v1
        return v0 + (v1 - v0) * ss((t - t0) / (t1 - t0))

    def add(self, t, v):
        self.k.append((t, v))
        self.k.sort(key=lambda p: p[0])


class Rig:
    def __init__(self, **d):
        self.T = {k: Track(v) for k, v in d.items()}

    def move(self, t0, t1, **vals):
        for p, v in vals.items():
            tr = self.T[p]
            tr.add(t0, tr(t0))
            tr.add(t1, v)

    def set(self, t, **vals):
        for p, v in vals.items():
            tr = self.T[p]
            tr.add(t - 0.001, tr(t - 0.001))
            tr.add(t, v)

    def __call__(self, t):
        return {k: tr(t) for k, tr in self.T.items()}
