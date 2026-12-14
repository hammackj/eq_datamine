# eq_datamine

Datamining EverQuest and EverQuest Legends from the game's own client files:
take a snapshot before and after each patch, say exactly what changed, and
show it on a local page built for recording videos.

Everything here reads files the game installs: the spell file, the string
tables, the achievement and faction tables, the zone list, the icon sheets
and the model archives. It does not read logs, packet captures or websites.

## Running it

```sh
cp datamine.example.json datamine.json   # point it at your installs
./datamine status
./datamine serve                         # http://127.0.0.1:8790/
```

Python 3.11+ with numpy, plus the `zstd` and ImageMagick (`magick`) commands.
Nothing to install or build.

## Patch day

```sh
./datamine prepatch legends      # the day before: keep the "before" side
# ... the patcher runs ...
./datamine snapshot legends      # the "after" side, read into a catalog
./datamine art legends           # before/after images, zone object counts
./datamine diff legends          # what changed, in the terminal
```

The before side only exists until the patcher runs. A snapshot keeps the
client's data tables and fingerprints every other file. `prepatch` also
copies every loose image and model archive (about 5 GB), checked against the
snapshot, so `art` can show what an image looked like before. Hotfixes land
between patches, so check the day before that the copy is there.

Games are `live` and `legends` on the command line.

## The page

- **Patch reveal**: pick two snapshots and see every change: spells (with
  icons and the game's own sentence, placeholders filled in), AAs,
  achievements, factions, zones, game strings, client messages and files,
  then the patch's art. *Present* steps through one card at a time (arrow
  keys), and the address bar remembers the card, so a recording can be set
  up again exactly.
- **Browse**: search any snapshot's spells, AAs, achievements, factions and
  zones, and open any of them in full.
- **Art & models**: the patch art for each patch, every icon sheet, and a
  renderer that draws any model archive in the install (turntable too).

Keys: `P` present, `←` `→` step, `G` green screen, `H` hide the top bar,
`Esc` close. The size menu scales the text for recording.

## How it is put together

| Path | What it is |
|---|---|
| `datamine`, `eq_datamine/__main__.py` | The command line |
| `eq_datamine/catalog.py` | One snapshot read into `cache/<game>/<label>/catalog.sqlite` |
| `eq_datamine/diff.py` | Two catalogs compared, section by section |
| `eq_datamine/spelltext.py` | Spell sentences and names (ported from eqdb) |
| `eq_datamine/media.py` | Icons, renders, before/after images |
| `eq_datamine/server.py`, `web/` | The local page |
| `eq_datamine/tools/` | The patch-day tools from eqldb, each reading the client's own files |
| `docs/legends-datamining.md` | eqldb's patch-day notes: the traps, and the patch history |

The tools under `eq_datamine/tools/` each start with a long docstring saying
what they do and what went wrong once. Read those before changing them.

A few rules the differ follows, each learned from a patch that went wrong:

- A section one snapshot could not read is **not compared**; it is never
  reported as "no change".
- Files the client or the player writes into the install (settings, logs, UI
  layouts, player map sets, the launcher's own backup) are left out of the
  patch's file list.
- Legends' `client/` staging mirror is folded into the files it copies.
- A renamed expansion or achievement category is one line, not hundreds of
  changed records.
- Snapshot labels sort by day, then before/after: `pre-patch` < `post-patch`
  < `pre-hotfix`, and a second patch that day (`-2`) comes after the first.

## What is not tracked

`snapshots/`, `cache/` and `media/` hold Daybreak's files and art, and stay on
this machine. Each catalog is about 110 MB and is rebuilt on demand, so
`cache/` can be deleted at any time. `snapshots/` and `media/` cannot be
regenerated once the patcher has moved on.

EverQuest is a registered trademark of Daybreak Game Company LLC. This
project is not affiliated with Daybreak Game Company LLC.

The code is MIT (`LICENSE`). The game data and art it reads are Daybreak's and are not in this repository.
