"""What changed between two snapshots of one game.

Section by section from the two catalogs. Rules learned the hard way (eqldb's
patch-day notes):

* A section either side could not read is `not_compared`, never "no change".
* Files the client or the player writes into the install (settings, logs, UI
  layouts, player map sets) are listed apart from patch content.
* `client/` is a staging mirror (Legends, from 17 Nov 2026): a file there that
  is byte-identical to its twin outside is folded into one row.
"""
import json
import sys

from . import catalog, spelltext, tools
from .config import Config

DIFF_VERSION = 6
SPELL_SKIP = {"game", "expansion_order", "description", "effects", "messages"}


def _load(c, table, cols="id, data"):
    return {r[0]: json.loads(r[1]) for r in c.execute(f"SELECT {cols} FROM {table}")}


def _present(c, name):
    r = c.execute("SELECT present FROM sections WHERE name=?", (name,)).fetchone()
    return bool(r and r[0])


def _changes(a, b, skip=()):
    out = []
    for k in sorted(set(a) | set(b)):
        if k in skip:
            continue
        if a.get(k) != b.get(k):
            out.append({"field": k, "old": a.get(k), "new": b.get(k)})
    return out


def slot_changes(ea, eb):
    """Per slot, in the file's own terms: "slot 1: calc 108 → 1002"."""
    a = {e["slot"]: e for e in ea}
    b = {e["slot"]: e for e in eb}
    out = []
    for n in sorted(set(a) | set(b)):
        if n not in a:
            out.append(f"slot {n}: added, {spelltext.effect_line(b[n])}")
        elif n not in b:
            out.append(f"slot {n}: removed, was {spelltext.effect_line(a[n])}")
        elif a[n] != b[n]:
            bits = []
            if a[n]["spa"] != b[n]["spa"]:
                bits.append(f"{spelltext.effect_name(a[n]['spa'])} → {spelltext.effect_name(b[n]['spa'])}")
            for k in ("base", "base2", "calc", "max"):
                if a[n].get(k) != b[n].get(k):
                    bits.append(f"{k} {a[n].get(k)} → {b[n].get(k)}")
            out.append(f"slot {n} ({spelltext.effect_name(b[n]['spa'])}): " + ", ".join(bits))
    return out


def spell_card(s, lookup=None):
    return {
        "id": s["id"], "name": s["name"], "icon": s.get("icon"),
        "classes": s.get("classes", {}),
        "summary": spelltext.summary(s),
        "text": spelltext.render(s, lookup),
        "effects": [spelltext.effect_line(e) for e in s.get("effects", [])],
        "expansion": s.get("expansion"),
    }


def diff_spells(ca, cb):
    a = _load(ca, "spells")
    b = _load(cb, "spells")
    look_a, look_b = a.get, b.get
    added = [spell_card(b[i], look_b) for i in sorted(set(b) - set(a))]
    removed = [spell_card(a[i], look_a) for i in sorted(set(a) - set(b))]
    changed = []
    for i in sorted(set(a) & set(b)):
        sa, sb = a[i], b[i]
        if sa == sb:
            continue
        fields = _changes(sa, sb, SPELL_SKIP)
        ta, tb = spelltext.render(sa, look_a), spelltext.render(sb, look_b)
        if ta != tb:
            fields.append({"field": "description", "old": ta, "new": tb})
        if sa.get("effects") != sb.get("effects"):
            fields.append({"field": "effects",
                           "old": [spelltext.effect_line(e) for e in sa.get("effects", [])],
                           "new": [spelltext.effect_line(e) for e in sb.get("effects", [])],
                           "said": slot_changes(sa.get("effects", []), sb.get("effects", []))})
        if sa.get("messages") != sb.get("messages"):
            fields.append({"field": "messages", "old": sa.get("messages"), "new": sb.get("messages")})
        if fields:
            card = spell_card(sb, look_b)
            card["changes"] = fields
            changed.append(card)
    # An expansion renamed (Legends: Ruins of Kunark -> Rulers of Kunark) moves
    # every spell in it. Say that once, and keep only spells with more to say.
    renames = {}
    for card in changed:
        for x in card["changes"]:
            if x["field"] == "expansion":
                renames.setdefault((x["old"], x["new"]), []).append(card["id"])
    moved = []
    for (o, n), ids in renames.items():
        if len(ids) >= 5:
            moved.append({"old": o, "new": n, "count": len(ids), "what": "Expansion"})
            idset = set(ids)
            for card in changed:
                if card["id"] in idset:
                    card["changes"] = [x for x in card["changes"] if x["field"] != "expansion"]
    changed = [c for c in changed if c["changes"]]
    return {"added": added, "removed": removed, "changed": changed, "moved": moved}


def starting_changes(a, b):
    """A faction's starting standings, as entries gained, lost and moved."""
    ka = {(x["kind"], x["id"]): x for x in a or []}
    kb = {(x["kind"], x["id"]): x for x in b or []}
    out = []
    for k in sorted(set(ka) | set(kb), key=str):
        x = kb.get(k) or ka.get(k)
        who = f"{x['who']} ({x['kind']})"
        if k not in ka:
            out.append(f"+ {who}: {kb[k]['adjust']:+}")
        elif k not in kb:
            out.append(f"− {who}: was {ka[k]['adjust']:+}")
        elif ka[k]["adjust"] != kb[k]["adjust"]:
            out.append(f"{who}: {ka[k]['adjust']:+} → {kb[k]['adjust']:+}")
    return out


def diff_keyed(ca, cb, table, card, skip=()):
    a, b = _load(ca, table), _load(cb, table)
    added = [card(b[i]) for i in sorted(set(b) - set(a))]
    removed = [card(a[i]) for i in sorted(set(a) - set(b))]
    changed = []
    for i in sorted(set(a) & set(b)):
        if a[i] != b[i]:
            ch = _changes(a[i], b[i], skip)
            for x in ch:
                if x["field"] == "starting":
                    x["said"] = starting_changes(x["old"], x["new"])
                    x["old"] = x["new"] = None
            ch = [x for x in ch if x.get("said") != []]
            if ch:
                x = card(b[i])
                x["changes"] = ch
                changed.append(x)
    return {"added": added, "removed": removed, "changed": changed}


def ach_card(a):
    return {"id": a["id"], "name": a["name"], "points": a.get("points"),
            "category": " / ".join(a.get("path") or [a.get("category") or ""]),
            "text": a.get("description", ""),
            "components": [x.get("text", "") for x in a.get("components", [])][:40]}


def fac_card(f):
    return {"id": f["id"], "name": f["name"], "category": f.get("category"),
            "text": f"{f.get('floor')} to {f.get('ceiling')}"}


def aa_card(a):
    ranks = a.get("ranks", [])
    return {"id": a["id"], "name": a["name"], "ranks": len(ranks),
            "text": ranks[-1] if ranks else ""}


def diff_zones(ca, cb):
    a = {r[0]: r[1] for r in ca.execute("SELECT id, name FROM zones")}
    b = {r[0]: r[1] for r in cb.execute("SELECT id, name FROM zones")}
    return {
        "added": [{"id": i, "name": b[i]} for i in sorted(set(b) - set(a))],
        "removed": [{"id": i, "name": a[i]} for i in sorted(set(a) - set(b))],
        "changed": [{"id": i, "name": b[i], "changes": [{"field": "name", "old": a[i], "new": b[i]}]}
                    for i in sorted(set(a) & set(b)) if a[i] != b[i]],
    }


def diff_strings(ca, cb):
    """dbstr rows by kind. Ids are scoped by type, so (type, id) is the key."""
    a = {(r[0], r[1]): (r[2], r[3]) for r in ca.execute("SELECT type, id, kind, text FROM strings")}
    b = {(r[0], r[1]): (r[2], r[3]) for r in cb.execute("SELECT type, id, kind, text FROM strings")}
    kinds = {}

    def put(key, what, old, new):
        kind = (b.get(key) or a.get(key))[0] or f"type {key[0]}"
        k = kinds.setdefault(kind, {"kind": kind, "type": key[0], "added": 0, "removed": 0,
                                    "changed": 0, "examples": []})
        k[what] += 1
        if len(k["examples"]) < 60:
            k["examples"].append({"id": key[1], "change": what, "old": old, "new": new})

    for key in sorted(set(b) - set(a)):
        put(key, "added", None, b[key][1])
    for key in sorted(set(a) - set(b)):
        put(key, "removed", a[key][1], None)
    for key in sorted(set(a) & set(b)):
        if a[key][1] != b[key][1]:
            put(key, "changed", a[key][1], b[key][1])
    return {"kinds": sorted(kinds.values(), key=lambda k: -(k["added"] + k["changed"] + k["removed"]))}


def diff_eqstr(ca, cb):
    a = dict(ca.execute("SELECT id, text FROM eqstr").fetchall())
    b = dict(cb.execute("SELECT id, text FROM eqstr").fetchall())
    return {
        "added": [{"id": i, "text": b[i]} for i in sorted(set(b) - set(a))],
        "removed": [{"id": i, "text": a[i]} for i in sorted(set(a) - set(b))],
        "changed": [{"id": i, "old": a[i], "new": b[i]} for i in sorted(set(a) & set(b)) if a[i] != b[i]],
    }


def diff_files(ca, cb):
    is_local = tools.module("diff-client.py").is_local
    a = {r[0]: (r[1], r[2]) for r in ca.execute("SELECT path, size, sha256 FROM files")}
    b = {r[0]: (r[1], r[2]) for r in cb.execute("SELECT path, size, sha256 FROM files")}
    patch, local = {"added": [], "removed": [], "changed": []}, []
    mirror = 0
    for p in sorted(set(a) | set(b)):
        if p in a and p in b and a[p][1] == b[p][1]:
            continue
        what = "added" if p not in a else "removed" if p not in b else "changed"
        # The launcher keeps a backup of itself when it self-updates.
        if is_local(p) or p.endswith(".bak"):
            local.append({"path": p, "change": what})
            continue
        if p.startswith("client/"):
            twin = p[len("client/"):]
            side = b if p in b else a
            if twin in side and side[twin][1] == side[p][1]:
                mirror += 1
                continue
        row = {"path": p, "size": (b.get(p) or a.get(p))[0]}
        if what == "changed":
            row["old_size"] = a[p][0]
        patch[what].append(row)
    patch["local"] = local
    patch["client_mirror_folded"] = mirror
    return patch


def component_changes(a, b):
    """An achievement's requirements, line by line."""
    ka = {x["index"]: x for x in a or []}
    kb = {x["index"]: x for x in b or []}
    out = []
    for i in sorted(set(ka) | set(kb)):
        x, y = ka.get(i), kb.get(i)
        if x == y:
            continue
        if not x:
            out.append(f"+ {y['text']}")
        elif not y:
            out.append(f"− {x['text']}")
        else:
            bits = []
            if x["text"] != y["text"]:
                bits.append(f"“{x['text']}” → “{y['text']}”")
            else:
                bits.append(y["text"])
            if x["kind"] != y["kind"]:
                bits.append(f"{x['kind']} → {y['kind']}")
            if x["value"] != y["value"]:
                bits.append(f"value {x['value']} → {y['value']}")
            if x.get("optional") != y.get("optional"):
                bits.append("now optional" if y.get("optional") else "no longer optional")
            out.append(", ".join(bits))
    return out


def diff_achievements(ca, cb):
    d = diff_keyed(ca, cb, "achievements", ach_card, skip=("game",))
    # A renamed category moves every achievement in it. Say that once.
    renames = {}
    for a in d["changed"]:
        for x in a["changes"]:
            if x["field"] == "path":
                renames.setdefault((tuple(x["old"] or []), tuple(x["new"] or [])), []).append(a["id"])
            elif x["field"] == "components":
                x["said"] = component_changes(x["old"], x["new"])
                x["old"] = x["new"] = None
    moved = []
    for (old, new), ids in renames.items():
        if len(ids) >= 5:
            moved.append({"old": " / ".join(old), "new": " / ".join(new), "count": len(ids),
                          "what": "Category"})
            for a in d["changed"]:
                if a["id"] in ids:
                    a["changes"] = [x for x in a["changes"] if x["field"] != "path"]
    d["changed"] = [a for a in d["changed"] if a["changes"]]
    d["moved"] = moved
    return d


SECTIONS = [
    ("spells", "spells", diff_spells),
    ("aa", "aa", lambda a, b: diff_keyed(a, b, "aa", aa_card)),
    ("achievements", "achievements", diff_achievements),
    ("factions", "factions", lambda a, b: diff_keyed(a, b, "factions", fac_card, skip=("game",))),
    ("zones", "zones", diff_zones),
    ("strings", "strings", diff_strings),
    ("eqstr", "eqstr", diff_eqstr),
    ("files", "files", diff_files),
]


def diff(cfg, game, old, new, force=False):
    out = cfg.cache_dir(game) / "diffs" / f"{old}__{new}.json"
    if out.is_file() and not force:
        d = json.loads(out.read_text(encoding="utf-8"))
        if d.get("version") == DIFF_VERSION:
            return d
    ca = catalog.open_catalog(cfg, game, old)
    cb = catalog.open_catalog(cfg, game, new)
    result = {"version": DIFF_VERSION, "game": game, "old": old, "new": new, "sections": {}}
    for name, need, fn in SECTIONS:
        if not (_present(ca, need) and _present(cb, need)):
            side = old if not _present(ca, need) else new
            result["sections"][name] = {"status": "not_compared",
                                        "note": f"{side} does not hold this section"}
            continue
        d = fn(ca, cb)
        d["status"] = "compared"
        result["sections"][name] = d
    ca.close()
    cb.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    return result


def counts(d):
    """{section: (added, changed, removed)} or None for not compared."""
    out = {}
    for k, s in d["sections"].items():
        if s.get("status") != "compared":
            out[k] = None
        elif k == "strings":
            out[k] = tuple(sum(x[w] for x in s["kinds"]) for w in ("added", "changed", "removed"))
        else:
            out[k] = (len(s.get("added", [])), len(s.get("changed", [])), len(s.get("removed", [])))
    return out


def main_diff(args):
    cfg = Config()
    gid = cfg.game(args.game)["id"]
    labels = cfg.labels(gid)
    new = args.new or labels[-1]
    old = args.old or labels[labels.index(new) - 1]
    d = diff(cfg, gid, old, new, force=args.force)
    if args.json:
        json.dump(d, sys.stdout)
        return
    print(f"{cfg.game(gid)['name']}: {old} -> {new}")
    for k, v in counts(d).items():
        if v is None:
            print(f"  {k:<13} not compared ({d['sections'][k]['note']})")
        else:
            print(f"  {k:<13} +{v[0]} ~{v[1]} -{v[2]}")
