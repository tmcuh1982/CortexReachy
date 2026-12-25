"""Transient analysis of a single, attributed two-second reaction."""

from dataclasses import dataclass
from itertools import pairwise
from math import isfinite
from statistics import median
from typing import Literal

Cue = Literal["laugh", "smile", "downturned", "uncertain"]


@dataclass(frozen=True, repr=False)
class Mouth:
    """Levelled coordinates, y down, distances normalized by eye separation."""

    left_y: float
    right_y: float
    centre_y: float
    width: float

    def valid(self) -> bool:
        return (
            all(
                isfinite(x) and 0 <= x <= 2
                for x in (self.left_y, self.right_y, self.centre_y, self.width)
            )
            and self.width > 0
        )


def _laugh(samples: tuple[int, ...]) -> bool:
    # 20 ms frames, voiced bursts separated by short pauses.
    if len(samples) != 32000 or any(
        type(x) is not int or abs(x) >= 32767 for x in samples
    ):
        return False
    frames = [samples[i : i + 320] for i in range(0, len(samples), 320)]
    levels = [(sum(x * x for x in f) / 320) ** 0.5 for f in frames]
    threshold = max(500, 4 * median(levels[:5]), max(levels) * 0.22)
    runs: list[tuple[int, int]] = []
    start = None
    for i, level in enumerate([*levels, 0]):
        if level >= threshold:
            if start is None:
                start = i
        elif start is not None:
            runs.append((start, i))
            start = None
    if len(runs) < 3:
        return False
    for index, (a, b) in enumerate(runs):
        if not 3 <= b - a <= 12 or (index and not 2 <= a - runs[index - 1][1] <= 12):
            return False
        frame = frames[(a + b) // 2]
        crossings = sum((x < 0) != (y < 0) for x, y in pairwise(frame))
        if not 3 <= crossings <= 22:
            return False
    return True


def detect(
    samples: tuple[int, ...], baseline: Mouth | None, faces: tuple[Mouth, ...]
) -> Cue:
    """Look for sustained bilateral changes against a pre-joke baseline."""
    if samples and len(samples) != 32000:
        return "uncertain"
    laugh = _laugh(samples)
    if not faces and baseline is None:
        return "laugh" if laugh else "uncertain"
    if not baseline or not baseline.valid() or len(faces) != 20:
        return "uncertain"
    up = down = 0
    smile = lowered = False
    for f in faces:
        if not f.valid():
            return "uncertain"
        delta = f.centre_y - baseline.centre_y
        left = delta + baseline.left_y - f.left_y
        right = delta + baseline.right_y - f.right_y
        up = (
            up + 1
            if min(left, right) > 0.035 and f.width > baseline.width * 1.08
            else 0
        )
        down = down + 1 if max(left, right) < -0.035 else 0
        smile |= up >= 5
        lowered |= down >= 5
    if lowered:
        return "uncertain" if laugh or smile else "downturned"
    if laugh:
        return "laugh"
    return "smile" if smile else "uncertain"


@dataclass(frozen=True, repr=False)
class Observation:
    attributed: bool = False
    samples: tuple[int, ...] = ()
    baseline: Mouth | None = None
    faces: tuple[Mouth, ...] = ()
