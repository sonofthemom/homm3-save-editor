# Save file layout (Horn of the Abyss 1.8.1, format 44.11)

Everything below was established by pattern matching on real saves and cross-checking with the
game: one long XL game (16 towns, 7 heroes) and five public test saves (4 to 45 towns). Rules that
rest on a single observation are marked INFERRED. Byte order is little endian. Offsets count from
the start of the uncompressed data.

Public sources used for cross-checking: Siniskalc `docs/KNOWLEDGE_BASE.md` (block order, player,
date, hero and town layouts), h3sed (artifact, creature and spell ids, artifact slots),
h3mtxt `ObjectClass` (map object classes). Fields not listed here are not decoded.

## Container

gzip file with the 10-byte header `1f 8b 08 00 00 00 00 00 02 03`, a deflate stream and the
8-byte gzip trailer. The stored CRC32 does not match the data in every HotA save seen.
Inflating the file as gzip fails with "incorrect data check"; inflating from offset 10 as raw
deflate (`zlib.decompressobj(-15)`) works. Writing the data back with the same 10-byte header and
a correct CRC produces a file the game loads. Nothing else in the file is checksummed or
encrypted, so byte edits are safe. Uncompressed size is 1 to 2 MB for XL maps.

Campaign saves (`.CGM`) and the Heroes 2 format (different magic) are not supported.

## Header

| offset | type | meaning |
|---|---|---|
| 0 | char[5] | `H3SVG` |
| 8 | u32 | format major, 44 |
| 12 | u32 | format minor, 11 |
| 90 | u32 | map size (144 = XL) |
| 94 | u8 | two levels (underground) when 1 |
| 95 | u16 | map name length |
| 97 | char[] | map name |
| after | u16, char[], u8 | description length, description, map difficulty 0-4 |

The random map generator puts its settings into the description (template, size, levels, humans,
HotA version).

## Blocks, in file order

map header and format remainder, **towns**, mines and dwellings, **date**, **players**, **hero
table**, **map objects**, creature banks, map cells, then many undocumented additions.

Every block is found by signature, not by offset, because the blocks before it vary in length.

### Game setup

Eight colour bytes (`FF` = colour not in the game, `0A` = computer, anything else = human), u8
difficulty, then the `.h3m` / `.h3c` file name. Colours are 0-7: Red, Blue, Tan, Green, Orange,
Purple, Teal, Pink.

### Date

`u16 day, u16 week, u16 month` followed by 32 zero bytes, 11 bytes after a run of 215 `FF` bytes.
The run makes the place unique: scanning for day/week/month alone finds dozens of false matches.
Four unexplained bytes sit in front of the record (`7f 01 02 00` in most saves, `02 01 02 00` in
one).

### Players

Eight records of 149 bytes, found through the marker `10 00 00 00` at +142 and colour + 1 at +148
of each record.

| offset | type | meaning |
|---|---|---|
| 0 | u8 | number of heroes |
| 1 | u8 | selected hero |
| 2 | u8[8] | hero ids |
| 10 | u8[2] | heroes offered in the tavern (255 = none) |
| 23 | u8 | number of towns |
| 24 | u8 | selected town |
| 25 | u8[72] | town indexes |
| 97 | i32[7] | wood, mercury, ore, sulfur, crystal, gems, gold |

Right before the first record: 32 zero bytes, then (INFERRED, seen in one game only) `u16` obelisk
count and one flag byte per obelisk with bit 0 = Red and bit 1 = Blue has visited it.

The human players are a separate list: eight `u32` flags (0/1) and `u32` current colour, with the
marker `FF 10` at +40. The current colour is the player whose turn it is.

### Towns

Records follow each other directly after the setup block.

| offset | type | meaning |
|---|---|---|
| 0 | u8 | owner (255 = neutral) |
| 1 | u8 | built something today (INFERRED) |
| 3 | u8 | faction (0 Castle ... 8 Conflux, 9 Cove, 10 Factory) |
| 4, 5, 6 | u8 | x, y, level |
| 9 | i32[7] | garrison creature types (-1 = empty) |
| 37 | i32[7] | garrison counts |
| 65 | u8 | hero sitting in the garrison slot (255 = none) |
| 66 | u8 | visiting hero (255 = none) |
| 67 | u8 | mage guild level 0-5 |
| 69 | u16 | name length, then the name (ASCII) |
| name + 0 | u16[7] | creatures available this week, base |
| name + 14 | u16[7] | creatures available, upgraded |
| name + 84 | u8[5] | spells per guild level |
| name + 89 | u64 | buildings visible |
| name + 97 | u64 | buildings built |
| name + 105 | u64 | buildings enabled |
| name + 113 | i32[5][6] | mage guild spells |

496 bytes follow the name in HotA 1.8. A hero in the garrison slot carries the army; the town's
own garrison is then empty.

Building bits (faction-independent ones; dwellings are faction-specific): 5 tavern, 7 fort,
8 citadel, 9 castle, 10 village hall, 11 town hall, 12 city hall, 13 capitol, 14 marketplace,
16 blacksmith, 30-36 dwelling of tier 1-7, 37-43 upgraded dwelling, 17-29 specials (name depends
on the faction, see `data/buildings.json`). Income per day: halls 500 / 1000 / 2000 / 4000 gold,
sawmill and ore pit 2, other mines 1, gold mine 1000.

### Hero table

The table follows the last town within about 1500 bytes. A hero record is 1160 bytes and has its
id at +36; base and stride are found by trying strides 1100-1300 until all 215 records have id,
owner (255 or 0-7) and a printable name. Each record is preceded by the hero's biography (length
`u32` at +22 of the record), so the block with the position sits at a variable distance in front
of it: `u16 x, u16 y, u16 z, u8 on map` there.

| offset | type | meaning |
|---|---|---|
| 26 | u8 | owner (255 = not in the game) |
| 28, 29 | i8 | morale, luck |
| 37 | u8 | hero class |
| 45, 49, 53 | i32, i32, u16 | destination x, y, level |
| 57 | u32 | movement points per day |
| 61 | u32 | movement points left |
| 65 | u32 | experience |
| 73 | u16 | mana left |
| 75 | u8 | level |
| 139 | u32[7] | army creature types (0 and `FFFFFFFF` = empty) |
| 167 | u32[7] | army counts |
| 195 | char[13] | name |
| 208 | u8[30] | secondary skill level per skill (0 none, 1-3) |
| 264 | u8[4] | attack, defense, power, knowledge, **including artifact bonuses** |
| 268 | u8[70] | spell book: one byte per spell id |
| 338 | u8[70] | spells currently available (book, tomes, artifacts) |
| 408 | u8[19][8] | artifact slots |
| 560 | u8[64][8] | backpack |
| 1073 | u8[9] | reserved-slot counters |
| 1095 | u8 | already moved this turn |

Artifact slots in order: helm, cloak, neck, weapon, shield, armor, two hand slots (rings and
gloves), feet, misc 1-4, ballista, ammo cart, first aid tent, catapult, spell book, misc 5. An
entry is `u16 id, u16 0, u32 FFFFFFFF`; an empty slot starts with `FFFF`. A spell scroll (id 1)
carries the spell id in the low word of the `u32`, or in the second `u16`.

A combination artifact stores its own id in the first slot group it uses and reserves the rest
through the counters at +1073 (helm, cloak, neck, weapon, shield, armor, hand, feet, side): the
reserved slots stay `FFFF`, the counter says how many. Example: Wizard's Well (side, side, side)
is one id in a misc slot with the side counter raised by 2. Moving a combination means moving all
of its parts. Which artifact takes which slots: `data/artifacts.json`.

### Mines and dwellings

`u32` count, then 62-byte records: owner, kind (0 sawmill, 1 alchemist lab, 2 ore pit, 3 sulfur,
4 crystal, 5 gems, 6 gold mine), flag, 7 x (`u32` type, `u32` count) guards, x, y, z. Then `u16`
count and 75-byte records: owner, type 17-20, creature, `u32` stock, x, y, z, guards.

### Map objects

Object definitions: `u16` name length, a `*.def` name, 33 bytes of properties with `u16` object
class at +26 and `u16` subtype at +28. Then `u16` count and 5-byte entries (`u16` definition
index, x, y, z). The position in entry *i* belongs to the object whose definition is in entry
*i + 1*. Class names are in `data/objects.json`.

### Sources of artifacts

- **Black Market stock**: `u32` count and that many lists of seven `u32` artifact ids
  (`FFFFFFFF` = sold), in the first 0x6000 bytes. List *k* is matched to the *k*-th
  `BLACK_MARKET` object in map order (INFERRED, one game).
- **Creature banks and Dragon Utopias**: after the hero table, `u16` count and variable records:
  seven `i32` creature types, seven `u32` counts, seven `u32` resources (gold last), `i32` reward
  creature, `u8` reward count, `u16` artifact count, the artifacts. A Utopia spans several records
  that share one entrance.
- **Bank entrances**: map cells with `u16` 16 (bank) or 25 (Utopia), `u16` subtype, `u16` object
  index, `u32` state at +6 whose bits 13-24 hold the bank index; top byte `FC` intact, `FE` cleared.
- **Artifacts on the map** (INFERRED): cells shaped `u16 5, u16 artifact id, u16 object index,
  u32 0` where the object is an `ARTIFACT` and the `u16` at +14 repeats the object index.

### Distances

Tiles, straight lines (Chebyshev), plus at most two hops through two-way monoliths (grouped by
subtype) or subterranean gates (paired by x, y). No pathfinding, roads or terrain.

## Not decoded

Map tiles, hero paths and movement, events, quests, seer huts, shrines, most object states,
wandering monster stacks, campaign data, the meaning of most bytes after the map cells.
