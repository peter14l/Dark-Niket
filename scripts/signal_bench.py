"""Handle a Signal Bench probe issue and redraw the shared trace + divergence meter.

Invoked by .github/workflows/signal-bench.yml with issue details in env vars.
Stores probe history in bench/state.json so README.md remains 100% text-free.
Only bench/state.json, README.md, assets/bench-trace.svg and assets/divergence.svg
are modified.
"""
from __future__ import annotations

import html
import json
import math
import os
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from design_tokens import ROOT, load_tokens, resolve, svg_style  # noqa: E402

README = ROOT / "README.md"
STATE_FILE = ROOT / "bench" / "state.json"
TRACE = ROOT / "assets" / "bench-trace.svg"
DIVERGENCE = ROOT / "assets" / "divergence.svg"
START, END = "<!-- BENCH:START -->", "<!-- BENCH:END -->"
OWNER = os.getenv("BENCH_OWNER", os.getenv("GITHUB_REPOSITORY", "Dark-Niket/Dark-Niket").split("/")[0] or "Dark-Niket")
REPO = os.getenv("GITHUB_REPOSITORY", f"{OWNER}/{OWNER}")
T = load_tokens()

PROBES = {
    "sine": "linearity",
    "square": "bandwidth",
    "pulse": "timing",
    "glitch": "noise",
    "lock": "phase restore",
}
PHASE_LOCK = 1.000000


def c(path: str) -> str:
    return resolve(T, path)


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {
                    "count": int(data.get("count", 0)),
                    "kind": str(data.get("kind", "standby")),
                    "divergence": float(data.get("divergence", PHASE_LOCK)),
                    "updated": str(data.get("updated", "1970-01-01 00:00")),
                    "log": list(data.get("log", []))[:8],
                }
        except (ValueError, KeyError, TypeError):
            pass
    return {
        "count": 0,
        "kind": "standby",
        "divergence": PHASE_LOCK,
        "updated": "2026-12-24 07:03",
        "log": [],
    }


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def waveform(kind: str, count: int) -> str:
    """Return a deterministic SVG path for the requested test signal."""
    if count == 0 or kind not in PROBES or kind == "lock":
        return "M0 105 H900"

    cycles = 3 + (count % 4)
    amp = 42 + (count % 3) * 6
    phase = (count % 7) * 0.35
    pts = []

    if kind == "sine":
        for x in range(0, 901, 6):
            y = 105 - amp * math.sin(2 * math.pi * cycles * x / 900 + phase)
            pts.append(f"{'M' if not pts else 'L'}{x} {y:.1f}")
    elif kind == "square":
        half = 900 / (cycles * 2)
        pts.append("M0 147")
        for i in range(cycles * 2):
            x0 = i * half
            y = 63 if i % 2 == 0 else 147
            pts.append(f"H{x0:.1f} V{y}")
        pts.append("H900")
    elif kind == "pulse":
        period = 900 / cycles
        width = period * 0.16
        pts.append("M0 147")
        for i in range(cycles):
            x0 = i * period + period * 0.25
            pts.append(f"H{x0:.1f} V56 H{x0 + width:.1f} V147")
        pts.append("H900")
    else:  # glitch: seeded noise with occasional spikes
        rng = random.Random(count * 7919 + 13)
        level = 105
        for x in range(0, 901, 9):
            level = max(76, min(134, level + rng.randint(-22, 22)))
            if rng.random() < 0.08:
                level = 42 if rng.random() < 0.5 else 168
            pts.append(f"{'M' if not pts else 'L'}{x} {level}")
    return " ".join(pts)


MOTION = """
.trace{stroke-dasharray:2200;animation:sweep 1.4s ease-out forwards}
.led{animation:blink 1.4s steps(2) infinite}
@keyframes sweep{from{stroke-dashoffset:2200}to{stroke-dashoffset:0}}
@keyframes blink{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.trace{animation:none;stroke-dashoffset:0}.led{animation:none}}
"""


def trace_svg(count: int, kind: str, stamp: str, log: list[dict] | None = None) -> str:
    path = waveform(kind, count)
    label = kind.upper() if count else "STANDBY"
    log = log or []
    recent = ""
    if log:
        chips = []
        for idx, entry in enumerate(log[:4]):
            x = 28 + idx * 212
            actor = html.escape(str(entry.get("actor", ""))[:14])
            pk = html.escape(str(entry.get("kind", "")).upper()[:6])
            num = entry.get("num", "")
            col = c("semantic.accent.nixie") if pk == "LOCK" else c("semantic.accent.signal")
            chips.append(
                f'<rect x="{x}" y="176" width="204" height="22" rx="4" fill="{c("component.panel.well")}" stroke="{c("component.panel.border")}" stroke-opacity=".6"/>'
                f'<text x="{x + 10}" y="191" font-size="9.5" font-weight="700" fill="{col}">#{num} {pk}</text>'
                f'<text x="{x + 194}" y="191" text-anchor="end" font-size="9.5" fill="{c("component.panel.dim")}">@{actor}</text>'
            )
        recent = "".join(chips)
    else:
        recent = (
            f'<text x="450" y="191" text-anchor="middle" font-size="10" letter-spacing="2" '
            f'fill="{c("component.trace.stamp")}">SCOPE IDLE  ·  SELECT A PROBE ABOVE TO INJECT</text>'
        )
    defs = (
        f'<pattern id="grid" width="30" height="30" patternUnits="userSpaceOnUse">'
        f'<path d="M30 0H0V30" fill="none" stroke="{c("component.trace.grid")}"/></pattern>'
        f'<filter id="l" x="-20%" y="-60%" width="140%" height="220%">'
        f'<feGaussianBlur stdDeviation="2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    )
    body = f"""<rect width="900" height="214" rx="12" fill="{c('component.trace.bg')}"/>
<rect x="10" y="10" width="880" height="194" rx="6" fill="url(#grid)" stroke="{c('component.trace.axis')}"/>
<path d="M10 105 H890" stroke="{c('component.trace.axis')}" stroke-dasharray="4 6" opacity=".7"/>
<path d="{path}" fill="none" stroke="{c('component.trace.beam')}" stroke-width="7" opacity=".14" stroke-linejoin="round" stroke-linecap="round"/>
<path class="trace" pathLength="2200" d="{path}" fill="none" stroke="{c('component.trace.beam')}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" filter="url(#l)"/>
<circle class="led" cx="30" cy="30" r="4" fill="{c('semantic.state.online')}"/>
<text x="42" y="34" font-size="12" fill="{c('component.trace.axis.label')}">CH1  TRIG'D  ·  {label}</text>
<text x="870" y="34" text-anchor="end" font-size="12" fill="{c('semantic.accent.nixie')}">PROBES: {count}</text>
<text x="30" y="166" font-size="10" fill="{c('component.trace.stamp')}">{html.escape(OWNER.upper())} / PHASELOCK SIGNAL BENCH</text>
<text x="870" y="166" text-anchor="end" font-size="10" fill="{c('component.trace.stamp')}">UTC {stamp}</text>
{recent}"""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 214" width="900" height="214" role="img" '
        f'aria-label="Shared oscilloscope trace: {label}, {count} probes logged">'
        f'<title>Shared oscilloscope trace</title>'
        f'<desc>Deterministic oscilloscope trace for {label}, showing {count} logged probes.</desc>'
        f'{svg_style(T, MOTION)}<defs>{defs}</defs>{body}</svg>\n'
    )


def divergence_svg(value: float, count: int, stamp: str) -> str:
    """Draw the shared seven-tube nixie divergence meter."""
    digits = f"{value:.6f}"
    field = "PHASE LOCK" if abs(value - PHASE_LOCK) < 0.0005 else ("α · ANALOG" if value < PHASE_LOCK else "β · DIGITAL")
    field_color = c("semantic.accent.signal") if field == "PHASE LOCK" else (
        c("semantic.accent.analog") if value < PHASE_LOCK else c("semantic.accent.digital"))
    step, start_x = 72, 312
    tubes = []
    defs = [
        f'<pattern id="dots" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".9" fill="{c("component.hero.grid")}" opacity="{c("component.hero.grid.opacity")}"/></pattern>',
        f'<pattern id="mesh" width="7" height="12.124" patternUnits="userSpaceOnUse"><path d="M0,0 L3.5,2.02 L3.5,6.06 L0,8.08 M3.5,6.06 L7,8.08 M7,0 L3.5,2.02" fill="none" stroke="{c("component.meter.mesh")}" stroke-width=".45" opacity=".55"/></pattern>',
        f'<radialGradient id="ember" cx="50%" cy="45%" r="60%"><stop offset="0" stop-color="{c("component.meter.filament")}" stop-opacity=".16"/><stop offset="100%" stop-color="{c("component.meter.filament")}" stop-opacity="0"/></radialGradient>',
        f'<linearGradient id="glass" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".09"/><stop offset=".25" stop-color="#fff" stop-opacity=".02"/><stop offset="1" stop-color="#fff" stop-opacity=".07"/></linearGradient>',
        f'<filter id="nx" x="-60%" y="-40%" width="220%" height="180%"><feGaussianBlur stdDeviation="4.5" result="b1"/><feGaussianBlur stdDeviation="1.4" result="b2"/><feMerge><feMergeNode in="b1"/><feMergeNode in="b2"/><feMergeNode in="SourceGraphic"/></feMerge></filter>',
        f'<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset=".55" stop-color="#fff"/><stop offset=".9" stop-color="#fff" stop-opacity="0"/></linearGradient>',
    ]
    for i, ch in enumerate(digits):
        tx = start_x + i * step
        shape = f"M{tx + 30},24 A30,30 0 0 1 {tx + 90},24 L{tx + 90},108 Q{tx + 90},114 {tx + 84},114 L{tx + 36},114 Q{tx + 30},114 {tx + 30},108 Z"
        defs.append(f'<clipPath id="c{i}"><path d="{shape}"/></clipPath>')
        tubes.append(f'<path d="{shape}" fill="{c("component.meter.tube.bg")}" opacity=".6"/>')
        tubes.append(f'<text x="{tx + 60}" y="102" font-size="70" font-weight="700" text-anchor="middle" fill="{c("component.meter.tube.ghost")}" opacity=".4">8</text>')
        tubes.append(f'<rect x="{tx + 30}" y="-6" width="60" height="120" fill="url(#mesh)" clip-path="url(#c{i})" opacity=".2"/>')
        lit = c("semantic.text.muted") if ch == "0" and i > 0 else c("component.meter.filament")
        tubes.append(
            f'<g class="flicker" filter="url(#nx)" style="animation-delay:{-i * 0.13:.2f}s">'
            f'<text x="{tx + 60}" y="102" font-size="70" font-weight="700" text-anchor="middle" fill="{lit}">{ch}</text>'
            f'<text x="{tx + 60}" y="102" font-size="70" font-weight="700" text-anchor="middle" fill="{c("component.meter.filament.core")}" opacity=".72">{ch}</text></g>'
        )
        tubes.append(f'<path d="{shape}" fill="url(#glass)" stroke="{c("component.meter.tube.stroke")}" stroke-opacity="{c("component.meter.tube.stroke.opacity")}" stroke-width="1"/>')
        tubes.append(f'<path d="M{tx + 40:.2f},21 L{tx + 40:.2f},106" stroke="#fff" stroke-opacity=".1" stroke-width="3" stroke-linecap="round"/>')
        tubes.append(f'<path d="M{tx + 56},28 Q{tx + 60},20 {tx + 64},28" fill="{c("component.meter.tube.bg")}" stroke="{c("component.meter.tube.stroke")}" stroke-opacity=".25"/>')

    body = f"""<rect width="900" height="150" rx="12" fill="{c('component.meter.panel.bg')}"/>
<ellipse cx="450" cy="70" rx="270" ry="80" fill="url(#ember)"/>
<rect width="900" height="150" rx="12" fill="url(#dots)"/>
<rect x=".75" y=".75" width="898.5" height="148.5" rx="11.25" fill="none" stroke="{c("component.meter.bezel")}" stroke-width="1.5"/>
<rect x="22" y="22" width="4" height="106" rx="2" fill="{field_color}"/>
<text x="40" y="54" font-size="11" font-weight="700" letter-spacing="2" fill="{c('component.panel.header')}">DIVERGENCE</text>
<text x="40" y="76" font-size="11" font-weight="700" letter-spacing="2" fill="{c('component.panel.header')}">METER</text>
<circle class="led" cx="44" cy="106" r="3.5" fill="{c('semantic.state.online')}"/>
<text x="56" y="110" font-size="10" font-weight="700" letter-spacing="1.5" fill="{c('component.panel.dim')}">CH-0</text>
{''.join(tubes)}
<rect x="790" y="42" width="86" height="26" rx="6" fill="{c('component.panel.well')}" stroke="{field_color}" opacity=".85"/>
<text x="833" y="59" text-anchor="middle" font-size="9.5" font-weight="700" letter-spacing="1" fill="{field_color}">{field}</text>
<text x="833" y="90" text-anchor="middle" font-size="11" font-weight="700" fill="{c('component.panel.title')}">PROBES: {count}</text>
<text x="833" y="110" text-anchor="middle" font-size="9" fill="{c('component.panel.dim')}">{stamp[:10]}</text>
<text x="40" y="136" font-size="9.5" font-weight="700" letter-spacing="1.6" fill="{c('component.panel.dim')}">1.000000 = PHASE LOCK  ·  BELOW: α ANALOG  ·  ABOVE: β DIGITAL</text>"""
    extra = ".flicker{animation:flicker 18s steps(1,end) infinite}@keyframes flicker{0%,100%{opacity:1}3%,52%,74%{opacity:.82}3.4%{opacity:.6}}@media (prefers-reduced-motion:reduce){.flicker{animation:none}}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 150" width="900" height="150" role="img" '
        f'aria-label="Shared divergence meter reading {digits}: {field}, {count} probes logged">'
        f'<title>Shared divergence meter</title>'
        f'<desc>Seven-tube nixie divergence meter reading {digits} in the {field} field, after {count} probes.</desc>'
        f'{svg_style(T, MOTION + extra)}<defs>{"".join(defs)}</defs>{body}</svg>\n'
    )


def divergence_from_log(log: list[dict]) -> float:
    """Replay probe history (newest-first entries) from the phase-lock baseline."""
    value = PHASE_LOCK
    for entry in reversed(log):
        kind = str(entry.get("kind", ""))
        seed = int(entry.get("issue", 0) or 0)
        rng = random.Random(seed * 31 + 17)
        delta = round(rng.uniform(0.01, 0.10), 6)
        if kind == "sine":
            value += delta
        elif kind == "square":
            value -= delta
        elif kind == "pulse":
            value += 0.025
        elif kind == "glitch":
            value += delta if rng.random() < 0.5 else -delta
        elif kind == "lock":
            value += (PHASE_LOCK - value) / 2
            if abs(value - PHASE_LOCK) < 0.0005:
                value = PHASE_LOCK
        value = min(1.999999, max(0.000001, value))
    return round(value, 6)


def render_block(count: int, value: float, kind: str) -> str:
    return "\n".join([
        f'<p align="center"><img src="assets/divergence.svg?n={count}" width="100%" '
        f'alt="Shared divergence meter: {value:.6f}, {count} probes logged" /></p>',
        f'<p align="center"><img src="assets/bench-trace.svg?n={count}" width="100%" '
        f'alt="Shared oscilloscope trace: {kind.upper() if count else "STANDBY"}, {count} probes logged" /></p>',
    ])


def replace_bench_block(doc: str, block: str) -> str:
    m = re.search(re.escape(START) + r"(.*?)" + re.escape(END), doc, re.S)
    if not m:
        raise SystemExit("BENCH markers missing or duplicated in README.md")
    return doc[:m.start(1)] + "\n" + block + "\n" + doc[m.end(1):]


def main():
    title = os.getenv("BENCH_TITLE", "").strip()
    actor = os.getenv("BENCH_ACTOR", "").strip()
    issue = os.getenv("BENCH_ISSUE", "").strip()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

    if "--rebuild" in sys.argv:
        state = load_state()
        value = divergence_from_log(state["log"])
        state["divergence"] = value
        TRACE.write_text(trace_svg(state["count"], state["kind"], state["updated"], state["log"]), encoding="utf-8")
        DIVERGENCE.write_text(divergence_svg(value, state["count"], state["updated"]), encoding="utf-8")
        doc = README.read_text(encoding="utf-8")
        doc = replace_bench_block(doc, render_block(state["count"], value, state["kind"]))
        README.write_text(doc, encoding="utf-8")
        save_state(state)
        print(f"Rebuilt bench SVGs: {value:.6f}, {state['count']} probes.")
        return

    if title == "calibrate":
        if actor.lower() != OWNER.lower():
            reply = f"@{actor} calibration is restricted to the bench owner (`{OWNER}`). No changes were made."
            state = None
        else:
            state = {
                "count": 0,
                "kind": "standby",
                "divergence": PHASE_LOCK,
                "updated": stamp,
                "log": [],
            }
            reply = "Calibration complete: trace reset to baseline, probe log cleared and divergence locked to 1.000000."
    elif title.startswith("probe|"):
        kind = title.split("|", 1)[1].strip().lower()
        if kind not in PROBES:
            reply = (
                f"@{actor} unknown probe `{kind}`. Available probes: "
                + ", ".join(f"`{p}`" for p in PROBES) + "."
            )
            state = None
        else:
            state = load_state()
            state["count"] += 1
            state["kind"] = kind
            state["updated"] = stamp
            entry = {
                "num": state["count"],
                "kind": kind,
                "actor": actor,
                "issue": int(issue) if issue.isdigit() else 0,
                "time": stamp,
            }
            state["log"] = ([entry] + state["log"])[:8]
            state["divergence"] = divergence_from_log(state["log"])
            reply = (
                f"@{actor} `{kind}` probe injected as **#{state['count']}** — {PROBES[kind]}. "
                f"Divergence is now `{state['divergence']:.6f}`. Closing this issue."
            )
    else:
        raise SystemExit("Nothing to do: unrecognised issue title")

    if state is not None:
        save_state(state)
        doc = README.read_text(encoding="utf-8")
        doc = replace_bench_block(doc, render_block(state["count"], state["divergence"], state["kind"]))
        README.write_text(doc, encoding="utf-8")
        TRACE.write_text(trace_svg(state["count"], state["kind"], stamp, state["log"]), encoding="utf-8")
        DIVERGENCE.write_text(divergence_svg(state["divergence"], state["count"], stamp), encoding="utf-8")

    out = os.getenv("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("reply<<BENCH_EOF\n" + reply + "\nBENCH_EOF\n")
    print(reply)


if __name__ == "__main__":
    main()
