"""Making a spell record readable: names for its numbers, and its sentence.

Ported from eqdb's `eqdb-core/src/spells.rs`, whose docs say why each choice
was made. The name tables in `data/spell_names.json` were extracted from that
file, so a name here is one eqdb already checked; a number with no name is
shown as its number, never guessed at.

The game ships an English sentence for most spells with placeholders in it
(`#1` slot 1's base, `@1` its maximum, `$1` its second base, `%z` the
duration, `*<ref>%N` another spell's name ...). `render()` fills them from the
spell's own numbers. A placeholder that cannot be filled is left as written:
a visible `#3` is a better failure than a confident `0`.
"""
import json

from .config import DATA

_NAMES = json.loads((DATA / "spell_names.json").read_text(encoding="utf-8"))
RESIST = {int(k): v for k, v in _NAMES["resist"].items()}
TARGET = {int(k): v for k, v in _NAMES["target"].items()}
SKILL = {int(k): v for k, v in _NAMES["skill"].items()}
AFFECT = {int(k): v for k, v in _NAMES["affect"].items()}

TICK_SECONDS = 6
PERMANENT_FORMULAS = (50, 51)


def duration_text(formula, ticks):
    if formula in PERMANENT_FORMULAS:
        return "permanent"
    if not ticks or ticks <= 0:
        return "instant"
    secs = ticks * TICK_SECONDS
    h, m, s = secs // 3600, (secs % 3600) // 60, secs % 60
    parts = [f"{h}h"] * bool(h) + [f"{m}m"] * bool(m) + [f"{s}s"] * bool(s)
    return "up to " + " ".join(parts)


def seconds(ms):
    if not ms or ms <= 0:
        return "—"
    return f"{ms // 1000}s" if ms % 1000 == 0 else f"{ms / 1000:.1f}s"


def effect_name(spa):
    return AFFECT.get(spa) or f"effect {spa}"


def effect_line(e):
    """One slot as a line: "hit points: 7500" / "movement speed: 40 (max 55)"."""
    name = effect_name(e["spa"])
    base, mx = e.get("base", 0), e.get("max", 0)
    v = f"{base}"
    if mx and mx != base:
        v += f" (max {mx})"
    if e.get("base2"):
        v += f", {e['base2']}"
    return f"{name}: {v}"


def _slot(effects, n):
    for e in effects:
        if e.get("slot") == n:
            return e
    return None


def _take_digits(text, i):
    j = i
    while j < len(text) and text[j].isdigit():
        j += 1
    return text[i:j], j


def render(spell, lookup=None, named=None):
    """The spell's description with its placeholders filled.

    `lookup(id)` returns another spell's record, for `*<ref>` tokens.
    `named` maps (tag, id) to a name for `{44}150401`-style references.
    """
    text = spell.get("description") or ""
    if not text:
        return ""
    for tail in ("}%Q", "}%C"):
        at = text.rfind(tail)
        if at >= 0 and not text[at + 3:].strip():
            open_ = text[:at].rfind("{")
            if open_ >= 0:
                text = text[:open_].rstrip()
    effects = spell.get("effects") or []
    dur = duration_text(spell.get("duration_formula", 0), spell.get("duration_ticks", 0))
    out = []
    subject = None
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "*":
            consumed = "*"
            ref_id = None
            i += 1
            if i < n and text[i].isdigit():
                d, i = _take_digits(text, i)
                consumed += d
                ref_id = int(d)
            elif i < n and text[i] == "%":
                consumed += "%"
                i += 1
                if i < n and text[i] == "R":
                    consumed += "R"
                    i += 1
                    ref_id = spell.get("recourse") or None
            elif i < n and text[i] in "#$@":
                which = text[i]
                consumed += which
                d, i = _take_digits(text, i + 1)
                consumed += d
                e = _slot(effects, int(d)) if d else None
                if e:
                    ref_id = {"#": e["base"], "@": e["max"] or e["base"]}.get(which, e.get("base2", 0))
            ref = lookup(ref_id) if (lookup and ref_id) else None
            if ref:
                subject = ref
            else:
                out.append(consumed)
            continue
        eff = (subject.get("effects") or []) if subject else effects
        sdur = duration_text(subject.get("duration_formula", 0), subject.get("duration_ticks", 0)) \
            if subject else dur
        src = subject or spell
        i += 1
        if c in "#@$":
            d, i = _take_digits(text, i)
            e = _slot(eff, int(d)) if d else None
            if e:
                v = e["base"] if c == "#" else (e["max"] or e["base"]) if c == "@" else e.get("base2", 0)
                out.append(str(abs(v)))
            else:
                out.append(c + d)
        elif c == "%":
            t = text[i] if i < n else ""
            if t in ("z", "Z"):
                i += 1
                out.append(sdur.removeprefix("up to "))
            elif t == "S":
                i += 1
                out.append(SKILL.get(spell.get("skill", -1), "%S"))
            elif t in ("H", "M", "L", "l", "T"):
                i += 1
                key = {"H": "hate", "M": "bonus_hate", "L": "hit_number",
                       "l": "hit_number", "T": "max_targets"}[t]
                v = abs(spell.get(key, 0) or 0)
                out.append(str(v) if v > 0 else "%" + t)
            elif t == "i":
                i += 1
                ms = spell.get("aoe_duration", 0) or 0
                if ms > 0:
                    s = ms / 1000
                    out.append(str(int(s)) if s == int(s) else str(s))
                else:
                    out.append("%i")
            elif t in ("N", "n"):
                i += 1
                out.append(subject["name"] if subject else "%" + t)
            elif t in ("J", "j"):
                i += 1
                v = src.get("aoe_range", 0) or 0
                out.append(str(v) if v > 0 else "%" + t)
            else:
                out.append("%")
        else:
            out.append(c)
        if c in "#@$%":
            subject = None
    s = "".join(out)
    if named and "{" in s:
        s = _put_names(s, named)
    return s


def _put_names(s, named):
    out, i = [], 0
    while True:
        j = s.find("{", i)
        if j < 0:
            out.append(s[i:])
            return "".join(out)
        out.append(s[i:j])
        close = s.find("}", j)
        if close > j:
            tag = s[j + 1:close]
            d, end = _take_digits(s, close + 1)
            if tag.isdigit() and d and (int(tag), int(d)) in named:
                out.append(named[(int(tag), int(d))])
                i = end
                continue
        out.append("{")
        i = j + 1


def summary(spell):
    """The short facts line a card shows under the name."""
    bits = []
    if spell.get("mana"):
        bits.append(f"{spell['mana']} mana")
    if spell.get("endurance"):
        bits.append(f"{spell['endurance']} endurance")
    ms = spell.get("cast_ms", 0)
    bits.append(f"cast {seconds(ms)}" if ms and ms > 0 else "instant cast")
    if spell.get("recast_ms"):
        bits.append(f"recast {seconds(spell['recast_ms'])}")
    d = duration_text(spell.get("duration_formula", 0), spell.get("duration_ticks", 0))
    if d != "instant":
        bits.append(d)
    r = RESIST.get(spell.get("resist"))
    if r and r != "unresistable":
        bits.append(r)
    t = TARGET.get(spell.get("target"))
    if t:
        bits.append(t)
    if spell.get("range"):
        bits.append(f"range {spell['range']}")
    return " · ".join(bits)
