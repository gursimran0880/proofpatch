"""Draw the flowcharts of the PDF guide: boxes, questions, arrows and labels at fixed places."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from pathlib import Path

ICONS = Path("site/icons.svg").read_text("utf-8")
GAP, CORNER = 26, 10


def icon(name: str, size: int = 24, extra: str = "") -> str:
    found = re.search(rf'<symbol id="{name}" viewBox="0 0 24 24">(.*?)</symbol>', ICONS, re.S)
    if not found:
        raise ValueError(f"no icon called {name}")
    return (
        f'<svg class="icon" style="{extra}" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'aria-hidden="true">{found.group(1)}</svg>'
    )


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    def side(self, name: str, shift: float = 0) -> tuple[float, float]:
        return {
            "t": (self.x + self.w / 2 + shift, self.y),
            "b": (self.x + self.w / 2 + shift, self.y + self.h),
            "l": (self.x, self.y + self.h / 2 + shift),
            "r": (self.x + self.w, self.y + self.h / 2 + shift),
        }[name]

    def hits(self, other: Box, slack: float = 1) -> bool:
        return (
            self.x + slack < other.x + other.w
            and other.x + slack < self.x + self.w
            and self.y + slack < other.y + other.h
            and other.y + slack < self.y + self.h
        )


@dataclass
class Chart:
    name: str
    height: float
    width: float = 682
    back: str = ""
    shapes: str = ""
    texts: str = ""
    boxes: list[Box] = field(default_factory=list)
    zones: list[Box] = field(default_factory=list)
    lines: list[tuple[list, tuple]] = field(default_factory=list)
    labels: list[tuple[str, Box]] = field(default_factory=list)

    def zone(self, x, y, w, h, title, kind="") -> None:
        """A place that holds several boxes, such as your computer."""
        if kind:
            self.zones.append(Box(x, y, w, h))
        self.back += f'<rect class="zone {kind}" x="{x}" y="{y}" width="{w}" height="{h}" rx="18"/>'
        self.texts += (
            f'<div class="zone-name {kind}" style="left:{x + 18}px;top:{y + 12}px">{title}</div>'
        )

    def box(self, x, y, w, h, kind, title, text="", symbol="") -> Box:
        """kind: step, you, ai, room, stop, good, gone or ask. An `ask` box is a question."""
        if kind == "ask":
            cut = 18
            points = (
                f"{x},{y + h / 2} {x + cut},{y} {x + w - cut},{y} "
                f"{x + w},{y + h / 2} {x + w - cut},{y + h} {x + cut},{y + h}"
            )
            self.shapes += f'<polygon class="ask" points="{points}"/>'
        else:
            self.shapes += (
                f'<rect class="{kind}" x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/>'
            )
        picture = icon(symbol, 26) if symbol else ""
        body = f"<b>{title}</b>" + (f"<span>{text}</span>" if text else "")
        self.texts += (
            f'<div class="node {kind}{" with-icon" if symbol else ""}" '
            f'style="left:{x}px;top:{y}px;width:{w}px;height:{h}px">{picture}<div>{body}</div></div>'
        )
        made = Box(x, y, w, h)
        self.boxes.append(made)
        return made

    def link(self, a: Box, b: Box, sides="bt", label="", tone="", *, bend=None, at=None,
             start=0.0, end=0.0) -> None:  # fmt: skip
        """An arrow from one side of a box to one side of another, with right-angle turns."""
        p, q = a.side(sides[0], start), b.side(sides[1], end)
        upright = [side in "tb" for side in sides]
        if upright[0] != upright[1]:
            points = [p, (p[0], q[1]) if upright[0] else (q[0], p[1]), q]
        elif (
            sides[0] != sides[1] and abs(p[0 if upright[0] else 1] - q[0 if upright[0] else 1]) < 1
        ):
            points = [p, q]
        else:
            axis = 1 if upright[0] else 0
            if bend is None and sides[0] == sides[1]:
                bend = (
                    max(p[axis], q[axis]) + GAP if sides[0] in "br"
                    else min(p[axis], q[axis]) - GAP
                )  # fmt: skip
            middle = (p[axis] + q[axis]) / 2 if bend is None else bend
            points = [p, (p[0], middle), (q[0], middle), q] if axis else [
                p, (middle, p[1]), (middle, q[1]), q]  # fmt: skip
        points = [
            point for i, point in enumerate(points)
            if i == 0 or abs(point[0] - points[i - 1][0]) + abs(point[1] - points[i - 1][1]) > 0.5
        ]  # fmt: skip
        self.shapes += (
            f'<path class="line {tone}" d="{_rounded(points)}" marker-end="url(#tip{tone})"/>'
        )
        self.lines.append((points, (a, b)))
        if label:
            if at is None:
                pairs = list(itertools.pairwise(points))
                long = max(pairs, key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
                at = ((long[0][0] + long[1][0]) / 2, (long[0][1] + long[1][1]) / 2)
            self.note(at[0], at[1], label, tone)

    def note(self, x, y, label, tone="") -> None:
        spot = Box(x, y, 0, 0)
        shade = " shaded" if any(spot.hits(zone, 0) for zone in self.zones) else ""
        self.texts += f'<div class="label {tone}{shade}" style="left:{x}px;top:{y}px">{label}</div>'
        longest = max(len(part) for part in label.split("<br>"))
        wide, tall = longest * 6.9 + 10, 18 * len(label.split("<br>"))
        self.labels.append((label, Box(x - wide / 2, y - tall / 2, wide, tall)))

    def problems(self) -> list[str]:
        """Overlaps that a reader would notice. The build stops if there are any."""
        found = []
        for i, one in enumerate(self.boxes):
            if one.x < 0 or one.y < 0 or one.x + one.w > self.width or one.y + one.h > self.height:
                found.append(f"box outside the chart: {one}")
            found += [f"boxes overlap: {one} {two}" for two in self.boxes[i + 1 :] if one.hits(two)]
        for points, ends in self.lines:
            for (x1, y1), (x2, y2) in itertools.pairwise(points):
                part = Box(min(x1, x2) - 1, min(y1, y2) - 1, abs(x1 - x2) + 2, abs(y1 - y2) + 2)
                for box in self.boxes:
                    if part.hits(box, 2.5):
                        kind = "its own box" if box in ends else "a box"
                        found.append(f"line {points} crosses {kind}: {box}")
        for label, space in self.labels:
            found += [f"label '{label}' covers {box}" for box in self.boxes if space.hits(box, 2)]
        return [f"{self.name}: {text}" for text in found]

    def html(self) -> str:
        tips = "".join(
            f'<marker id="tip{tone}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path class="tip {tone}" '
            'd="M0 0L10 5L0 10z"/></marker>'
            for tone in ("", "yes", "no")
        )
        return (
            f'<figure class="chart" role="img" aria-label="{self.name}" '
            f'style="width:{self.width}px;height:{self.height}px">'
            f'<svg width="{self.width}" height="{self.height}"><defs>{tips}</defs>'
            f"{self.back}{self.shapes}</svg>{self.texts}</figure>"
        )


def _rounded(points: list[tuple[float, float]]) -> str:
    path = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for before, corner, after in zip(points, points[1:], points[2:], strict=False):
        ends = []
        for other in (before, after):
            length = abs(other[0] - corner[0]) + abs(other[1] - corner[1])
            share = min(CORNER, length / 2) / length
            ends.append(tuple(corner[i] + (other[i] - corner[i]) * share for i in (0, 1)))
        path += (
            f"L{ends[0][0]:.1f} {ends[0][1]:.1f}Q{corner[0]:.1f} {corner[1]:.1f} "
            f"{ends[1][0]:.1f} {ends[1][1]:.1f}"
        )
    return path + f"L{points[-1][0]:.1f} {points[-1][1]:.1f}"
