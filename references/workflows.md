# Workflows

Commands are run as `python3 <skill>/scripts/homm3save.py <command>`, `<skill>` being the
directory of the skill. A parse takes 2 to 5 seconds per save; every edit parses the source and the result.

## Where the saves are

- `find` lists them: the folder of a running game first (Wine process under Linux), then the
  usual Proton and Wine prefixes, newest first.
- HotA writes `Games/AUTOSAVE.GM1` at the end of every human turn and keeps numbered copies in
  `Games/<map name>/<N>.GM1`; `Games/BATTLE.GM1` is the state before the last battle. File times
  are local time.
- The load dialog of the game shows the file names without extension. Avoid `&`, quotes and
  commas in names for a save that the user should load; `MYEDIT.GM1` is safest.

Work on a copy: the game overwrites the autosave every turn, and an edit in place of a file the
game is about to read is a race.

## "What's going on in my save?"

```sh
python3 scripts/homm3save.py info  SAVE
python3 scripts/homm3save.py report SAVE
python3 scripts/homm3save.py threats SAVE
```

Check `info` first. A wrong HotA version shows as a broken map name, a date like month 900, or
heroes called `?`. Then summarize from `report`: date, resources and income, towns (hall, fort,
buildings, available creatures), each hero (level, army and its value, artifacts, spells), mines.
`threats` gives the enemy heroes by strength with the distance to the nearest towns and the
defence value of every town.

The autosave is written when the human turn ends: the human's heroes show 0 movement left and the
enemy's full movement. Say so when the user wonders why their hero "cannot move".

## "Which sets can I merge, and where do I get the rest?"

```sh
python3 scripts/homm3save.py sources SAVE
python3 scripts/homm3save.py sources SAVE --refs Vidomina,Ranloo
```

Reads in three groups: already assembled, ready to assemble (all parts owned, with the heroes
holding them), missing parts with every source found: enemy heroes (colour, name, level, army
value, position), Black Markets, creature banks with their guards, artifacts still on the map.
Distances come from the two strongest heroes by default. On-map artifacts, the market-to-object
pairing and obelisk flags are inferred: recommend confirming them in the game.

## "Show me pictures"

```sh
python3 <skill>/scripts/homm3save.py pics SAVE --lang ru              # where, parts, gear
python3 <skill>/scripts/homm3save.py pics SAVE --what gallery --out shots
python3 <skill>/scripts/homm3save.py pics SAVE --hero Thunar,Vidomina
```

The files land in `pics_<save name>/` of the current directory (or in `--out`). Put them in the
reply with `<img src="pics_AUTOSAVE/where.png" alt="...">`. Needs Pillow.

- `where.png`: both map levels with towns, every hero (army value; for enemies the number of
  needed parts carried), artifacts on the ground (large when needed), Black Markets and the
  creature banks that keep a needed part.
- `parts.png`: one block per combination that is not assembled: every part with its icon, green
  frame when owned (by whom), red frame with the kinds of sources otherwise.
- `gear.png`: a card per hero: the worn slots laid out like the game's inventory (cells shaded
  green are held by a combination) and the 64 backpack cells.
- `gallery.png`: every icon with id and name, to tell one from another.

Icons are read from the game folder at run time. Without a game folder (the command says so)
and for HotA's own artifacts and combinations the picture uses tiles with initials.

## "Raise the units to N"

```sh
python3 scripts/homm3save.py edit army SAVE --hero Vidomina --count 500 --out V500.GM1
python3 scripts/homm3save.py edit army SAVE --town Mossden --count 500 --out G500.GM1
```

Every army slot that already holds a creature gets N; empty slots stay empty (a count without a
creature type would be a broken stack) and N = 0 empties the slots. A hero standing in a town's
garrison slot carries the army, so name the hero, not the town; the command says so when the
town's garrison is empty.
Only the count bytes change (4 per slot; the type bytes too when N is 0).

## "Assemble the sets in the save and spread the backpack"

```sh
python3 scripts/homm3save.py edit combos SAVE --out SETS.GM1
python3 scripts/homm3save.py edit combos SAVE --conjure --main Ranloo,Vidomina --out SETS.GM1 \
    --sets "Titan's Thunder@Darkstorn, Statue of Legion@Aine, Cornucopia@Henrietta"
```

- Without `--sets`: every combination whose parts are all owned, on an automatic hero.
- `@Hero` pins the carrier. Without it the hero is chosen when its turn comes: the one where
  the combination pushes the fewest artifacts into the backpack, then the emptiest one.
- `--conjure` creates parts that nobody owns. It needs an explicit `--sets`: conjuring is a
  cheat the user should ask for by name.
- `--main A,B`: A's backpack is emptied into the pool, A is stripped for parts first and B
  last; both are served last when artifacts are handed out. The pool (plus everything pushed
  out of slots) is re-distributed: combinations first, then by bonus and cost, each to the hero
  with the fewest equipped artifacts that has a free slot; scrolls go to a spell book owner who
  lacks the spell; the rest fills the smallest backpacks.

The command prints what was conjured, what was consumed from whom, who got what, and the primary
skills before and after. It refuses to continue if an artifact would be lost.

## "Give this hero the best artifacts"

```sh
python3 scripts/homm3save.py edit gear SAVE --hero Thunar --build dragon --out THUNAR.GM1
python3 scripts/homm3save.py edit gear SAVE --hero Nagash --build angelic --out NAGASH.GM1
python3 scripts/homm3save.py edit gear SAVE --hero Aine --artifacts "Bow of the Sharpshooter, Wizard's Well" --out AINE.GM1
```

Everything the hero wore (war machines included, catapult and spell book stay) goes to the
backpack, the build is equipped, the three war machines are added, spells of the tomes become
available and mana is filled to the new maximum. `dragon` suits a hero that will be attacked by
casters (troops immune to spells of levels 1-4), `angelic` a mixed army that should not suffer
morale penalties. Names must match the game's artifact names; the command proposes the closest
one on a typo.

## Before handing an edited save to the user

1. The edit command already re-parsed the result and printed the hero's army, worn artifacts and
   backpack. Read it: the expected artifact in the expected slot, no `(?!)` creature names.
2. State the byte count ("N bytes differ from the source") and where the file is.
3. In-place edits (`--in-place`) leave `<name>.bak.GM1` beside the file; mention it.
4. The user loads the file from the game's load menu. The game's own saves written afterwards
   are the proof: compare with `report` if there is any doubt.

## When something is off

| Message | Meaning, action |
|---|---|
| `not a Heroes 3 save` | Not `H3SVG`: another game or a campaign save |
| `game setup not found` / `towns not found` / `hero table not found` | Unknown save format (other HotA version). Report it, do not edit |
| `player N is not in this game` | Use a colour from `info` |
| `no hero named 'X' (did you mean Y?)` | Name as the game spells it, see `report` |
| `X is empty: the army is carried by garrisoned hero Y` | Use `--hero Y` |
| `X is already assembled on one of the heroes` | Nothing to do for that combination |
| `X fits no hero of player N` | Every hero's slots are taken by combinations; free one first or name a carrier with fewer artifacts |
| `X does not fit together with the rest of the build` | The slot groups overlap; see `data/artifacts.json` for the slots of each |
| `backpack of X is full` | The hero carries 64 items; `combos` first to spread them |
| `artifact conservation violated` | Should never happen; nothing was written. Report it as a bug |
