---
name: homm3-save-editor
description: >-
  Parse, analyze and edit Heroes of Might and Magic III / Horn of the Abyss save files
  (.GM1: AUTOSAVE.GM1, numbered saves; also "HoMM3", "HotA", "Horn of the Abyss", "Герои 3",
  "хота", "сейв"). Reports the game state (date, resources, towns, heroes, armies, artifacts,
  mines), shows which combination artifacts can be assembled and where the missing parts are,
  draws pictures of it (map, artifact icons, hero inventories), and edits heroes: army sizes,
  combination artifacts, a full artifact build. Use when the user asks to find, inspect, analyze
  or cheat-edit a HoMM3/HotA save.
license: MIT
metadata:
  author: Igor Afonin
  version: "1.1.0"
---

# HoMM3 / HotA save editor

Python 3.8+, standard library only; pictures additionally need Pillow (`pip install Pillow`).
`S` below is the path to a save and `<skill>` the directory of this skill:

```sh
python3 <skill>/scripts/homm3save.py <command> ...
```

Verified on Horn of the Abyss 1.8.1 saves (format 44.11). Other HotA versions and plain
SoD saves are untested; the parser locates blocks by signature, so a wrong version shows up as
nonsense in `info`, not as an error.

## Workflow

1. **Locate.** `find` lists saves on this machine, newest first. The game rewrites
   `AUTOSAVE.GM1` every turn: copy the save to a scratch directory and work on the copy.
2. **Sanity-check.** `info` must show a plausible map name, date and players. If it does not,
   stop and report the save as unsupported instead of guessing.
3. **Analyze.** `report` for the game state, `threats` for who can reach which town,
   `sources` for combination artifacts. Answer from these outputs and quote the numbers.
4. **Edit** a copy with `edit ...`. The command writes a new file, re-parses it and prints the
   result and the number of bytes that differ from the source.
5. **Show** what is easier to see than to read: `pics` draws the map of the sources, the sets
   with their icons and the heroes' inventories. Offer it when the user asks for pictures.
6. **Report back:** what changed, the output paths, what was verified (re-parse, byte count,
   artifact conservation) and that loading the save in the game is the only full proof.

## Commands

`--player N` (colour 0-7: Red, Blue, Tan, Green, Orange, Purple, Teal, Pink) defaults to the
human player whose turn it is.

| Command | Output |
|---|---|
| `find` | Saves on this machine (running game folder, Proton and Wine prefixes) |
| `info S` | Map, date, players |
| `report S` | Resources, mines, income, towns (buildings, available creatures, garrison), heroes (army, gear, backpack, skills, spells), map objects |
| `threats S` | Enemy heroes against the player's towns, player's heroes against enemy towns, town defence values, distances |
| `sources S` | Combination artifacts: parts owned and by whom, missing parts with every known source (enemy heroes, Black Markets, creature banks, on-map), distances |
| `pics S` | PNG pictures in `pics_<save name>/` of the current directory: `where.png` (map of the sources), `parts.png` (sets with icons), `gear.png` (hero inventories), on request `gallery.png` (every artifact icon) |
| `edit army S --hero H --count N` | Every occupied army slot of hero H set to N (`--town T` for a town garrison) |
| `edit combos S [--sets "A@Hero, B"] [--conjure] [--main A,B]` | Combination artifacts assembled, backpacks re-distributed |
| `edit gear S --hero H [--build dragon\|angelic \| --artifacts "A, B"]` | H stripped and equipped with the build, war machines, tome spells, full mana |

Edits write `<save>_<army|combos|gear>.<ext>` next to the source; `--out FILE` names the
output, `--in-place` overwrites the source after saving a `.bak` copy beside it.

### Pictures

```sh
python3 <skill>/scripts/homm3save.py pics S --lang ru                  # where, parts, gear
python3 <skill>/scripts/homm3save.py pics S --what where,gallery --out shots
python3 <skill>/scripts/homm3save.py pics S --hero Thunar,Vidomina     # inventories of these heroes only
```

- Show a picture in the reply with `<img src="pics_AUTOSAVE/where.png" alt="...">`, the path
  relative to the working directory. `--out` picks another directory.
- Icons come from the player's own game folder (`Data/H3ab_bmp.lod`), found through a running
  game or the usual Proton and Wine prefixes; `--game-dir` names it. Nothing from the game is
  part of the skill.
- The game folder holds icons of the classic artifacts only. HotA's own artifacts and
  combinations appear as tiles with initials, combinations with miniatures of their parts.
- `--lang ru` or `en` picks the wording of the labels.

### Choosing what to edit

- `army`: counts of slots that already hold creatures. Empty slots stay empty; count 0 empties
  the slots.
- `combos`: without `--sets`, every combination whose parts the player fully owns is assembled
  on an automatically chosen hero. `--sets` lists combinations; `@Hero` pins the carrier,
  otherwise the hero is chosen where the combination displaces the fewest artifacts.
  `--conjure` creates parts that nobody owns (needs an explicit `--sets`). `--main A,B`:
  A's backpack is spread over the other heroes; A and B are served last.
- `gear`: `dragon` = Power of the Dragon Father + Wizard's Well + Tome of Earth + Tome of Air;
  `angelic` = Angelic Alliance + Elixir of Life + Wizard's Well + Tome of Air. Everything the
  hero wore goes to the backpack.

## Facts that shape the answer

- `AUTOSAVE.GM1` is written when the human player's turn ends. It therefore shows the start of
  the opponent's turn: the human's heroes have 0 movement left, the enemy's have full movement.
- "value" of an army is the game's AI value (creature AI value x count). It ranks armies well;
  it is not a battle prediction.
- Primary skills stored in the save include artifact bonuses. The editor shifts them when it
  moves artifacts, so "A/D/P/K before -> after" is what the game will show.
- Distances are straight lines plus at most two monolith or subterranean gate hops, in tiles.
- Inferred, not confirmed in the game: on-map artifacts still lying around, the pairing of
  Black Market stock with market objects, obelisk visit flags. Say so when quoting them.

## Limits

- Not decoded: map tiles, hero paths, quests, timed events, most object states, campaigns.
- The editor changes heroes only. Towns, resources and the map are read, not written.
- Artifacts whose bonuses are unknown are left in the backpack rather than equipped.

Byte-level layout and the derivation of every rule: `references/format.md`. Step-by-step
recipes for typical requests: `references/workflows.md`. Check an installation or a new
HotA version with `python3 <skill>/scripts/selftest.py S`.
