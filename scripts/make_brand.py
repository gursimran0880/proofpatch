"""Draw the logo files and the icon set. Every shape is defined here, so nothing is edited by hand.

python scripts/make_brand.py
"""

from __future__ import annotations

from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
INK, LAGOON, PINE, BREEZE, MINT, FOAM = (
    "#0b2f2b", "#00504a", "#0e8f6e", "#3ed3a4", "#b8f2d6", "#e8fff1",
)  # fmt: skip

# The mark is a P whose missing corner is filled by a patch. The check in the P is the proof.
P = (
    "M12 4H36a8 8 0 0 1 8 8V18a8 8 0 0 1-8 8H29a3 3 0 0 0-3 3V36a8 8 0 0 1-8 8H12"
    "a8 8 0 0 1-8-8V12a8 8 0 0 1 8-8Z"
)
CHECK = "M15.5 15l5.5 5.5L32.5 9.5"


def mark(body: str, check: str, patch: str) -> str:
    return (
        f'<path fill="{body}" d="{P}"/><rect x="30" y="30" width="14" height="14" rx="5" '
        f'fill="{patch}"/><path fill="none" stroke="{check}" stroke-width="4" '
        f'stroke-linecap="round" stroke-linejoin="round" d="{CHECK}"/>'
    )


# The wordmark is drawn from circles and lines on one grid: x-height 40, circle radius 20.
BOWL = "M{l} 20a20 20 0 1 0 40 0a20 20 0 1 0-40 0"
LETTERS = {
    "p": ("M0 0V62" + BOWL.format(l=0), 40),
    "r": ("M0 0V40M0 20A20 20 0 0 1 18 0", 18),
    "o": (BOWL.format(l=0), 40),
    "f": ("M22-26H20A12 12 0 0 0 8-14V40M-2 0H21", 21),
    "a": ("M40 0V40" + BOWL.format(l=0), 40),
    "t": ("M8-16V28A12 12 0 0 0 20 40H22M-2 0H21", 21),
    "c": ("M34.1 5.9A20 20 0 1 0 34.1 34.1", 34),
    "h": ("M0-26V40M0 19A19 19 0 0 1 38 19V40", 38),
}
GAPS = {"pr": 19, "ro": 9, "oo": 15, "of": 13, "fp": 17, "pa": 15, "at": 14, "tc": 11, "ch": 16}


def wordmark(color: str) -> tuple[str, float]:
    x, parts, word = 0.0, [], "proofpatch"
    for index, letter in enumerate(word):
        path, width = LETTERS[letter]
        parts.append(f'<path transform="translate({x:g} 0)" d="{path}"/>')
        x += width + GAPS.get(word[index : index + 2], 0)
    group = (
        f'<g fill="none" stroke="{color}" stroke-width="9.5" stroke-linecap="round" '
        f'stroke-linejoin="round">{"".join(parts)}</g>'
    )
    return group, x


def svg(width: float, height: float, body: str, title: str = "ProofPatch") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" '
        f'width="{width:g}" height="{height:g}" role="img"><title>{title}</title>{body}</svg>\n'
    )


def lockup(body: str, check: str, patch: str, text: str) -> str:
    letters, width = wordmark(text)
    placed = f'<g transform="translate(60 15.4) scale(.46)">{letters}</g>'
    return svg(60 + width * 0.46 + 3, 48, mark(body, check, patch) + placed)


def app_icon() -> str:
    tile = (
        '<defs><linearGradient id="g" x1="0" y1="1" x2="1" y2="0">'
        f'<stop stop-color="{MINT}"/><stop offset=".45" stop-color="{BREEZE}"/>'
        f'<stop offset="1" stop-color="{PINE}"/></linearGradient></defs>'
        '<rect width="64" height="64" rx="15" fill="url(#g)"/>'
    )
    return svg(
        64,
        64,
        f'{tile}<g transform="translate(6.4 6.4) scale(1.067)">{mark(INK, "#fff", "#fff")}</g>',
    )


# Icons: 24 px grid, 1.75 px round lines, and one mint patch in each, like the logo.
# Each entry is (patch, lines). The patch is painted first.
ICONS = {
    "copy": ("M9 9h11v11H9z", "M15 5.5A1.5 1.5 0 0 0 13.5 4h-8A1.5 1.5 0 0 0 4 5.5v8A1.5 1.5 0 0 0 5.5 15M10.5 9h8a1.5 1.5 0 0 1 1.5 1.5v8a1.5 1.5 0 0 1-1.5 1.5h-8A1.5 1.5 0 0 1 9 18.5v-8A1.5 1.5 0 0 1 10.5 9z"),
    "sandbox": ("M12 12l8-4.5v9L12 21z", "M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9"),
    "repair": ("M4.7 15.7l5-5 3.6 3.6-5 5a2.550 2.550 0 0 1-3.6-3.6z", "M20 7.2a5 5 0 0 1-6.7 6.1l-5 6a2.550 2.550 0 0 1-3.6-3.6l6-5A5 5 0 0 1 16.8 4l-2.6 2.6.4 2.8 2.8.4z"),
    "proof": ("M12 3l7 2.5V11c0 4.5-3 8-7 10z", "M12 3l7 2.5V11c0 4.5-3 8-7 10-4-2-7-5.5-7-10V5.5zM8.8 11.8l2.3 2.3 4.2-4.4"),
    "approve": ("M3.5 20a6 6 0 0 1 11 0z", "M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM3 20c.6-3 3-5 6-5s5.4 2 6 5M15.5 10l2 2L21.5 7.5"),
    "read": ("M14 3v5h5z", "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M8.5 13h7M8.5 16.5h4.5"),
    "search": ("M10.5 6.5a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.3 15.3L20 20"),
    "edit": ("M4 20l1-4.5L8.5 19z", "M14.5 5.5l4 4M4 20l1-4.5L15.8 4.7a2 2 0 0 1 2.8 0l.7.7a2 2 0 0 1 0 2.8L8.5 19z"),
    "command": ("M3 6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2.5H3z", "M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM7 11.5l2.5 2.2L7 16M12.5 16H16"),
    "explain": ("M7.5 9h9v4.5h-9z", "M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM7.5 9h9M7.5 12.5H13"),
    "clock": ("M12 12V6.5a5.5 5.5 0 0 1 4.8 8.2z", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3.2 2"),
    "steps": ("M14 4h6v5h-6z", "M4 20v-5h5.5v-5H14V4.5h6"),
    "pass": ("M12 5.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13z", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12.3l2.8 2.7L16 9.5"),
    "fail": ("M12 5.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13z", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9 9l6 6M15 9l-6 6"),
    "false-fix": ("M12 4l8.5 15h-17z", "M10.7 4.3L3 18a1.5 1.5 0 0 0 1.3 2.2h15.4A1.5 1.5 0 0 0 21 18L13.3 4.3a1.5 1.5 0 0 0-2.6 0zM12 9.5V13M12 16.5v.1"),
    "no-network": ("M9.5 19a2.5 2.5 0 1 1 5 0 2.5 2.5 0 0 1-5 0z", "M4 4l16 16M8.5 14.3a5.5 5.5 0 0 1 4-1.3M5 10.8a10 10 0 0 1 3.7-2.3M12.3 7.5A10 10 0 0 1 19 10.8M12 18.5v.1"),
    "lock": ("M5 11h14v9H5z", "M7 11h10a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2zM8 11V8a4 4 0 0 1 8 0v3M12 14.5v2"),
    "key": ("M8 11a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", "M8 19.5a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9zM11.3 11.7L19.5 3.5M16 7l3 3M8 15v.1"),
    "model": ("M9 9h6v6H9z", "M8 5h8a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3zM9 9h6v6H9zM9 5V2.5M15 5V2.5M9 21.5V19M15 21.5V19M5 9H2.5M5 15H2.5M21.5 9H19M21.5 15H19"),
    "download": ("M5 15h14v5H5z", "M12 4v10M8 10.5l4 4 4-4M4.5 16.5V18a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-1.5"),
    "code": ("M10 5h4l-2 14h-3z", "M8 7.5L3.5 12 8 16.5M16 7.5l4.5 4.5-4.5 4.5M13.5 5l-3 14"),
    "play": ("M8 5.5l10 6.5L8 18.5z", "M8 5.5l10 6.5L8 18.5z"),
    "pause": ("M7 5h3v14H7zM14 5h3v14h-3z", "M8.5 5.5v13M15.5 5.5v13"),
    "back": ("", "M14.5 5.5L8 12l6.5 6.5"),
    "next": ("", "M9.5 5.5L16 12l-6.5 6.5"),
}  # fmt: skip


def icon_sprite() -> str:
    symbols = "".join(
        f'<symbol id="{name}" viewBox="0 0 24 24">'
        + (f'<path fill="var(--patch,{BREEZE})" d="{patch}"/>' if patch else "")
        + '<path fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" '
        f'stroke-linejoin="round" d="{lines}"/></symbol>\n'
        for name, (patch, lines) in ICONS.items()
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg">\n{symbols}</svg>\n'


def files() -> dict[str, str]:
    return {
        "icon.svg": app_icon(),
        "icons.svg": icon_sprite(),
        "brand/logo.svg": lockup(LAGOON, FOAM, BREEZE, INK),
        "brand/logo-reversed.svg": lockup("#fff", LAGOON, BREEZE, "#fff"),
        "brand/logo-mono.svg": lockup("#000", "#fff", "#000", "#000"),
        "brand/mark.svg": svg(48, 48, mark(LAGOON, FOAM, BREEZE)),
        "brand/mark-reversed.svg": svg(48, 48, mark("#fff", LAGOON, BREEZE)),
        "brand/app-icon.svg": app_icon(),
    }


def main() -> None:
    (SITE / "brand").mkdir(parents=True, exist_ok=True)
    for name, text in files().items():
        (SITE / name).write_text(text, "utf-8", newline="\n")
    print(f"wrote {len(files())} files, {len(ICONS)} icons")


if __name__ == "__main__":
    main()
