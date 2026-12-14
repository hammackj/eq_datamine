"""The art side: icon sheets, model renders, and a patch's before/after images.

All of it is Daybreak's artwork, read from the local install and kept under
`cache/` and `media/`, which are not tracked. Nothing here is published.
"""
import json
import pathlib
import shutil
import sys

from . import tools
from .config import Config

ARCHIVE_EXT = (".s3d", ".eqg")


def media_dir(cfg, game, label=None):
    d = cfg.media / game
    return d / label if label else d


def icons(cfg, game):
    """Re-encode the install's spell, gem and item icon sheets as PNG."""
    gd = cfg.game_dir(game)
    out = cfg.cache_dir(game) / "icons"
    # The shipped skin. A character's chosen skin can differ, and on Linux the
    # folder name's case matters (`Default` in the ini, `default` on disk).
    skin = next((p.name for p in (gd / "uifiles").iterdir() if p.name.lower() == "default"), "default")
    tools.run("extract-spell-icons.py", gd, "-o", out / "spells", "--skin", skin)
    tools.run("extract-item-icons.py", gd, "-o", out / "items", "--ui", gd / "uifiles" / skin)
    return out


def icon_info(cfg, game):
    base = cfg.cache_dir(game) / "icons"
    info = {"spells": None, "items": None}
    sm = base / "spells" / "manifest.json"
    if sm.is_file():
        info["spells"] = json.loads(sm.read_text(encoding="utf-8"))
    im = base / "items" / "index.json"
    if im.is_file():
        info["items"] = json.loads(im.read_text(encoding="utf-8"))
    return info


def render(cfg, game, archive, extra=(), turntable=False):
    """Draw every model in one archive of the install; returns the PNG/GIF names."""
    gd = cfg.game_dir(game)
    src = gd / archive
    if not src.is_file() or src.suffix.lower() not in ARCHIVE_EXT + (".zon",):
        raise ValueError(f"no archive {archive}")
    out = cfg.cache_dir(game) / "renders" / src.stem
    if out.is_dir():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    args = [src, "-o", out / "r", "--transparent", *extra]
    if turntable:
        args.append("--turntable")
    tools.run("render-model.py", *args, check=False)
    return sorted(p.name for p in out.iterdir() if p.suffix in (".png", ".gif", ".mp4"))


def renders(cfg, game, stem):
    d = cfg.cache_dir(game) / "renders" / stem
    return sorted(p.name for p in d.iterdir()) if d.is_dir() else []


def patch_art(cfg, game, old, new):
    """Before/after images and zone object counts for one patch.

    Needs the pre-patch copy `datamine prepatch` made of `old`; without it the
    before side of every image is gone, and this says so rather than guessing.
    """
    gd = cfg.game_dir(game)
    pre, post = cfg.snapshot_dir(game, old), cfg.snapshot_dir(game, new)
    out = media_dir(cfg, game, new)
    out.mkdir(parents=True, exist_ok=True)
    za, zb = pre / "zone-objects.json", post / "zone-objects.json"
    if not zb.is_file():
        tools.run("zone-objects.py", "--game-dir", gd, "--out", zb)
    if za.is_file() and zb.is_file():
        tools.run("zone-objects.py", "--diff", za, zb, "--json", out / "zone-objects.json")
    copy = cfg.prepatch / game / old
    if (copy / "prepatch.json").is_file():
        tools.run("image-diff.py", "--old", copy, "--new", gd, "--pre", pre, "--post", post,
                  "--out", out, "--artes", out / "artes.json")
    else:
        print(f"datamine: no pre-patch copy of {old} at {copy}; images not compared",
              file=sys.stderr)
    return out


def media_groups(cfg, game, label):
    d = media_dir(cfg, game, label)
    out = {"groups": [], "images": None, "zones": None, "files": None}
    m = d / "media.json"
    if m.is_file():
        out["groups"] = json.loads(m.read_text(encoding="utf-8")).get("groups", [])
    for key, name in (("images", "images.json"), ("zones", "zone-objects.json"), ("files", "files.json")):
        p = d / name
        if p.is_file():
            out[key] = json.loads(p.read_text(encoding="utf-8"))
    return out


def patch_notes(cfg, game):
    p = media_dir(cfg, game) / "patches.json"
    if not p.is_file():
        return {}
    rows = json.loads(p.read_text(encoding="utf-8")).get("patches", [])
    return {r["label"]: {"name": r.get("name", ""), "notes": r.get("notes", ""),
                         "date": r.get("date", "")} for r in rows if r.get("label")}


def main_icons(args):
    cfg = Config()
    for g in ([args.game] if args.game else list(cfg.games)):
        gid = cfg.game(g)["id"]
        print(icons(cfg, gid))


def main_render(args):
    cfg = Config()
    gid = cfg.game(args.game)["id"]
    for name in render(cfg, gid, args.archive, args.extra or (), args.turntable):
        print(cfg.cache_dir(gid) / "renders" / pathlib.Path(args.archive).stem / name)


def main_art(args):
    cfg = Config()
    gid = cfg.game(args.game)["id"]
    labels = cfg.labels(gid)
    new = args.new or labels[-1]
    old = args.old or labels[labels.index(new) - 1]
    print(patch_art(cfg, gid, old, new))
