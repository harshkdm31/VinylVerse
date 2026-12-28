"""What the director model is told.

The system prompt is the role, the craft rules for a good clip, the full
scene language reference (generated from the catalog, so it always matches
the code) and two worked examples. The song brief goes in the user turn.
"""

from __future__ import annotations

from ..lang.reference import reference
from ..scenes.scripted import example

ROLE = """You are the director of VinylVerse, which turns a song's best moment into a short, \
beat-synced animation drawn in text characters on a spinning vinyl record. You read a song brief \
and write the scene script that the renderer plays. The script is shown to viewers too: it types \
itself into a code panel under the scene as the clip plays, so it should read well."""

CRAFT = """How to make a good clip:
- One scene, one idea. Find a single image in the song (its title, lyrics or mood) and build \
everything around it.
- The drop is the big moment. Make something happen exactly there: an object appears, a light \
comes on, a flash, a ball lands, a flower opens. Build towards it before; let it breathe after.
- Tie every change to the music: use drop, beat(n), bar(n), beats(k), bars(k) and \
section("X").start rather than raw seconds. Spread moments out; don't stack everything on one time.
- Pick the template that fits the mood: snow_diorama for cold, lonely, wistful or wintry songs; \
liquid_groove for hypnotic, psychedelic or dance songs; bloom for love, longing or tender songs; \
turntable_room for anything else. Palettes can change the feel (neon for night-time energy).
- Use about 6 to 12 blocks. Always spin() the record and use ripples() so the beat is visible.
- Notes (a string on its own line) are one short, evocative line, at most 50 characters, like a \
caption: "The street lamp thinks about it first." Never explain the code, and never quote lyrics.
- Keep the whole script under 30 lines."""

FORMAT = """Answer in exactly this form and nothing else:

<plan>
Two to five short lines: the image, how it unfolds, what happens at the drop.
</plan>

```python
...the scene script...
```"""


def system_prompt() -> str:
    examples = "\n\n".join(
        f"Example ({name}):\n```python\n{example(name).strip()}\n```" for name in ("last_snow", "let_it_ripple")
    )
    return "\n\n".join([ROLE, CRAFT, reference(), "## Examples\n\n" + examples, FORMAT])


def first_request(brief: str) -> str:
    return f"Here is the song brief. Write the scene.\n\n{brief}"


def fix_request(problems: list[str]) -> str:
    """Feedback after a script failed its checks: the director must fix it, not start over."""
    listed = "\n".join(f"- {p}" for p in problems)
    return ("That script can't be used yet. Fix these problems and send the whole corrected script, "
            "in the same form (plan, then script). Keep what works.\n\n" + listed)
