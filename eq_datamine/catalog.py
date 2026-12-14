"""One snapshot, read once into SQLite: `cache/<game>/<label>/catalog.sqlite`.

The snapshot's kept files are unpacked into a scratch directory shaped like an
install (checked against the manifest's digests by diff-client's `unpack`),
the client readers run over it, and what they say is loaded into tables the
page and the differ can query. The readers are eqldb's, unchanged.

A section the snapshot cannot supply (old snapshots kept fewer files) is
recorded as missing in `sections`, never as empty: an empty table would read
as "the patch removed everything" when the truth is "not compared".
"""
import json
import pathlib
import shutil
import sqlite3
import sys
import tempfile

from . import tools
from .config import Config

SCHEMA_VERSION = 3

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE sections (name TEXT PRIMARY KEY, present INTEGER, rows INTEGER, note TEXT);
CREATE TABLE files (path TEXT PRIMARY KEY, size INTEGER, sha256 TEXT, kept INTEGER, shipped INTEGER);
CREATE TABLE spells (id INTEGER PRIMARY KEY, name TEXT, icon INTEGER, data TEXT);
CREATE TABLE achievements (id INTEGER PRIMARY KEY, name TEXT, category TEXT, points INTEGER, data TEXT);
CREATE TABLE ach_categories (name TEXT, path TEXT);
CREATE TABLE factions (id INTEGER PRIMARY KEY, name TEXT, category TEXT, data TEXT);
CREATE TABLE aa (id INTEGER PRIMARY KEY, name TEXT, data TEXT);
CREATE TABLE zones (id INTEGER PRIMARY KEY, name TEXT, data TEXT);
CREATE TABLE strings (type INTEGER, id INTEGER, kind TEXT, text TEXT, PRIMARY KEY (type, id));
CREATE TABLE eqstr (id INTEGER PRIMARY KEY, text TEXT);
CREATE TABLE races (id INTEGER, gender INTEGER, code TEXT, data TEXT, PRIMARY KEY (id, gender));
CREATE VIRTUAL TABLE search USING fts5(kind UNINDEXED, id UNINDEXED, name, body, tokenize='unicode61 remove_diacritics 2');
"""


def path_of(cfg, game, label):
    return cfg.cache_dir(game, label) / "catalog.sqlite"


def is_current(db):
    if not db.is_file():
        return False
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        v = c.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        c.close()
        return v and int(v[0]) == SCHEMA_VERSION
    except sqlite3.Error:
        return False


def open_catalog(cfg, game, label, build_if_missing=True):
    db = path_of(cfg, game, label)
    if not is_current(db):
        if not build_if_missing:
            return None
        build(cfg, game, label)
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def _rows(path, sep="^"):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip():
            yield line.split(sep)


def build(cfg, game, label, force=False):
    snap = cfg.snapshot_dir(game, label)
    if not (snap / "manifest.json").is_file():
        raise SystemExit(f"datamine: no snapshot {game}/{label}")
    out = path_of(cfg, game, label)
    if is_current(out) and not force:
        return out
    print(f"reading {game}/{label} ...", file=sys.stderr)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = out.with_suffix(".building")
    tmp_db.unlink(missing_ok=True)
    c = sqlite3.connect(tmp_db)
    c.executescript(SCHEMA)
    sections = {}

    def section(name, rows, note=""):
        sections[name] = (1, rows, note)

    def missing(name, note):
        sections[name] = (0, 0, note)

    manifest = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    for k in ("game", "label", "taken_at", "game_dir_name"):
        c.execute("INSERT INTO meta VALUES (?, ?)", (k, str(manifest.get(k, ""))))
    c.execute("INSERT INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSION),))
    c.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?)",
                  [(f["path"], f.get("size"), f.get("sha256"), int(bool(f.get("kept"))),
                    int(bool(f.get("shipped", True)))) for f in manifest["files"]])
    section("files", len(manifest["files"]))

    dc = tools.module("diff-client.py")
    cfg.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="datamine-", dir=cfg.cache) as td:
        td = pathlib.Path(td)
        gd = td / "game"
        gd.mkdir()
        dc.unpack(snap, gd)
        res = gd / "Resources"

        # Spells: spells_us.txt + spells_us_str.txt + dbstr_us.txt.
        if (gd / "spells_us.txt").is_file():
            tools.run("import-spells.py", gd, "-o", td / "spells.json", "--game", game)
            data = json.loads((td / "spells.json").read_text(encoding="utf-8"))
            rows = []
            for s in data["spells"]:
                rows.append((s["id"], s["name"], s.get("icon"), json.dumps(s, separators=(",", ":"))))
            c.executemany("INSERT OR REPLACE INTO spells VALUES (?,?,?,?)", rows)
            c.execute("INSERT INTO meta VALUES ('class_order', ?)", (json.dumps(data.get("class_order", [])),))
            c.executemany("INSERT INTO search VALUES ('spell', ?, ?, ?)",
                          [(s["id"], s["name"], s.get("description") or "") for s in data["spells"]])
            section("spells", len(rows))
        else:
            missing("spells", "spells_us.txt not kept in this snapshot")

        # dbstr: every string, plus the AA ladders the reader assembles.
        if (gd / "dbstr_us.txt").is_file():
            tools.run("import-dbstr.py", gd / "dbstr_us.txt", "-o", td / "dbstr.json")
            d = json.loads((td / "dbstr.json").read_text(encoding="utf-8"))
            srows = []
            for group in ("kinds", "unnamed"):
                for kind, k in d.get(group, {}).items():
                    for sid, text in k.get("entries", {}).items():
                        srows.append((k["type"], int(sid), kind if group == "kinds" else "", text))
            c.executemany("INSERT OR REPLACE INTO strings VALUES (?,?,?,?)", srows)
            section("strings", len(srows))
            aa = d.get("aa", [])
            c.executemany("INSERT OR REPLACE INTO aa VALUES (?,?,?)",
                          [(a["id"], a["name"], json.dumps(a, separators=(",", ":"))) for a in aa])
            c.executemany("INSERT INTO search VALUES ('aa', ?, ?, ?)",
                          [(a["id"], a["name"], " ".join(a.get("ranks", [])[:1])) for a in aa])
            section("aa", len(aa))
        else:
            missing("strings", "dbstr_us.txt not kept")
            missing("aa", "dbstr_us.txt not kept")

        if (res / "Achievements").is_dir():
            tools.run("import-achievements-client.py", "--resources", res, "-o", td / "ach.json",
                      "--game", game)
            d = json.loads((td / "ach.json").read_text(encoding="utf-8"))
            c.executemany("INSERT OR REPLACE INTO achievements VALUES (?,?,?,?,?)",
                          [(a["id"], a["name"], a.get("category"), a.get("points"),
                            json.dumps(a, separators=(",", ":"))) for a in d["achievements"]])
            c.executemany("INSERT INTO ach_categories VALUES (?,?)",
                          [(x["name"], json.dumps(x.get("path", []))) for x in d.get("categories", [])])
            c.executemany("INSERT INTO search VALUES ('achievement', ?, ?, ?)",
                          [(a["id"], a["name"], a.get("description") or "") for a in d["achievements"]])
            section("achievements", len(d["achievements"]))
        else:
            missing("achievements", "Resources/Achievements not kept")

        if (res / "Faction").is_dir() and (gd / "dbstr_us.txt").is_file():
            tools.run("import-faction-client.py", "--resources", res, "--dbstr", gd / "dbstr_us.txt",
                      "-o", td / "fac.json", "--game", game)
            d = json.loads((td / "fac.json").read_text(encoding="utf-8"))
            c.executemany("INSERT OR REPLACE INTO factions VALUES (?,?,?,?)",
                          [(f["id"], f["name"], f.get("category"),
                            json.dumps(f, separators=(",", ":"))) for f in d["factions"]])
            c.executemany("INSERT INTO search VALUES ('faction', ?, ?, '')",
                          [(f["id"], f["name"]) for f in d["factions"]])
            section("factions", len(d["factions"]))
        else:
            missing("factions", "Resources/Faction not kept")

        zn = res / "ZoneNames.txt"
        if zn.is_file():
            zrows = []
            for r in _rows(zn):
                if r[0].strip().isdigit():
                    zrows.append((int(r[0]), r[1], json.dumps(r[2:])))
            c.executemany("INSERT OR REPLACE INTO zones VALUES (?,?,?)", zrows)
            c.executemany("INSERT INTO search VALUES ('zone', ?, ?, '')", [(z[0], z[1]) for z in zrows])
            section("zones", len(zrows))
        else:
            missing("zones", "Resources/ZoneNames.txt not kept")

        eq = gd / "eqstr_us.txt"
        if eq.is_file():
            erows = []
            for line in eq.read_text(encoding="utf-8", errors="replace").splitlines()[2:]:
                sid, _, text = line.partition(" ")
                if sid.isdigit():
                    erows.append((int(sid), text))
            c.executemany("INSERT OR REPLACE INTO eqstr VALUES (?,?)", erows)
            section("eqstr", len(erows))
        else:
            missing("eqstr", "eqstr_us.txt not kept")

        rd = gd / "racedata.txt"
        if rd.is_file():
            rrows = {}
            for r in _rows(rd):
                # Keyed by (race id, gender), not race id (eqldb's trap: the
                # wrong key gave 66 "differences" where there were 18).
                if len(r) > 2 and r[0].isdigit() and r[1].isdigit():
                    code = r[-8] if len(r) >= 8 else ""
                    rrows[(int(r[0]), int(r[1]))] = (int(r[0]), int(r[1]), code, json.dumps(r))
            c.executemany("INSERT OR REPLACE INTO races VALUES (?,?,?,?)", rrows.values())
            section("races", len(rrows))
        else:
            missing("races", "racedata.txt not kept")

    c.executemany("INSERT INTO sections VALUES (?,?,?,?)",
                  [(k, *v) for k, v in sections.items()])
    c.commit()
    c.execute("VACUUM")
    c.close()
    shutil.move(tmp_db, out)
    print(f"  {out}", file=sys.stderr)
    return out


def main_build(args):
    cfg = Config()
    games = [args.game] if args.game else list(cfg.games)
    for g in games:
        gid = cfg.game(g)["id"]
        labels = [args.label] if args.label else cfg.labels(gid)
        for label in labels:
            build(cfg, gid, label, force=args.force)
