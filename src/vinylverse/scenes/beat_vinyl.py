"""The first beat-reactive scene, now written in the scene language.

Kept as a function so existing code and tests keep working; it renders
the bundled ``classic`` example script.
"""

from __future__ import annotations

from ..clock import Clock
from ..render import Canvas, Grid
from .scripted import flash_at as _flash_at
from .scripted import lamp_at, render_spec, ripples_at  # noqa: F401  (re-exported)

_LAST: list = [None, None]  # (clock, spec) of the last call; a clip renders one clock


def beat_vinyl(grid: Grid, clock: Clock, t: float) -> Canvas:
    from .scripted import example, load_scene

    if _LAST[0] is not clock:
        _LAST[:] = [clock, load_scene(example("classic"), clock)]
    return render_spec(grid, _LAST[1], clock, t)


def flash_at(clock: Clock, t: float) -> float:
    """Flash level of the classic scene (one flash on the drop)."""
    from ..lang.run import drop_time
    from ..lang.spec import Effect

    return _flash_at([Effect("flash", {"at": drop_time(clock), "strength": 1.0}, 0)], t)
