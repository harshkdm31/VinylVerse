"""What the director leaves on disk.

scene.py      the accepted script (or scene_rejected.py, the last draft, on failure)
plan.md       the director's short plan and the song brief it worked from
director.json every attempt: the gate it failed, problems, warnings, tokens, timings
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .direct import Attempt, Direction, DirectorError


def write_direction(d: Direction, out: str | Path, key: str = "") -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "scene.py").write_text(d.script)
    (out / "plan.md").write_text(_plan_md(d.plan, d.brief, d.model))
    report = _report(True, d.model, d.attempts, key=key, title=d.spec.title, template=d.spec.template,
                     palette=d.spec.palette, warnings=d.warnings)
    (out / "director.json").write_text(json.dumps(report, indent=1))
    return report


def write_failure(e: DirectorError, out: str | Path) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    last = next((a for a in reversed(e.attempts) if a.script), None)
    if last:
        (out / "scene_rejected.py").write_text(last.script)
    (out / "plan.md").write_text(_plan_md(last.plan if last else "", e.brief, e.model))
    report = _report(False, e.model, e.attempts, error=str(e))
    (out / "director.json").write_text(json.dumps(report, indent=1))
    return report


def _report(ok: bool, model: str, attempts: list[Attempt], **extra) -> dict:
    return {
        "ok": ok,
        "model": model,
        "attempts": len(attempts),
        "input_tokens": sum(a.input_tokens for a in attempts),
        "output_tokens": sum(a.output_tokens for a in attempts),
        "model_seconds": round(sum(a.seconds for a in attempts), 2),
        "render_seconds": round(sum(a.render_seconds for a in attempts), 2),
        **extra,
        "history": [{k: v for k, v in asdict(a).items() if k not in ("script", "frames")} for a in attempts],
    }


def _plan_md(plan: str, brief: str, model: str) -> str:
    return (f"# Director's plan\n\n_Model: {model}_\n\n{plan or '(no plan given)'}\n\n"
            f"## Song brief\n\n```\n{brief}\n```\n")
