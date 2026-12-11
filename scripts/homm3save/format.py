"""Byte-level access to Heroes III / Horn of the Abyss save files (.GM1, .GM2, ...).

Everything here was verified on Horn of the Abyss 1.8.1 saves (format 44.11). Offsets and
locating rules follow the public notes of Siniskalc (docs/KNOWLEDGE_BASE.md) and h3sed.
See references/format.md before changing anything.
"""
import difflib
import struct
import zlib

from . import gamedata

COLORS = ["Red", "Blue", "Tan", "Green", "Orange", "Purple", "Teal", "Pink"]
DIFFICULTIES = ["Easy 80%", "Normal 100%", "Hard 130%", "Expert 160%", "Impossible 200%"]
RESOURCES = ["wood", "mercury", "ore", "sulfur", "crystal", "gems", "gold"]
MINE_KINDS = ["sawmill", "alchemist lab", "ore pit", "sulfur dune", "crystal cavern", "gem pond", "gold mine"]
HERO_SLOTS = ("helm", "cloak", "neck", "weapon", "shield", "armor", "hand", "hand", "feet", "side", "side", "side",
              "side", "ballista", "ammo", "tent", "catapult", "spellbook", "side")  # slot groups as in the game data
FIXED_SLOTS = {13, 14, 15, 16, 17}  # war machines, catapult, spell book: not handled as artifacts
N_HEROES = 215
EMPTY = b"\xff" * 8

u16 = lambda d, o: struct.unpack_from("<H", d, o)[0]
u32 = lambda d, o: struct.unpack_from("<I", d, o)[0]
i32 = lambda d, o: struct.unpack_from("<i", d, o)[0]
u64 = lambda d, o: struct.unpack_from("<Q", d, o)[0]


def text(d, o, n):
    return d[o:o + n].decode("cp1251", "replace")


def inflate(raw):
    """Uncompressed bytes of a save. HotA writes a wrong CRC32, so the stream is inflated raw."""
    if raw[:2] != b"\x1f\x8b":
        return bytes(raw)
    o = zlib.decompressobj(-15)
    data = o.decompress(raw[10:])
    if not o.eof:
        raise ValueError("truncated gzip stream")
    return data


def gzip_bytes(header, data):
    """Re-pack with the 10-byte gzip header of the source file (HotA's own header)."""
    co = zlib.compressobj(6, zlib.DEFLATED, -15)
    return header + co.compress(bytes(data)) + co.flush() + struct.pack("<II", zlib.crc32(data) & 0xFFFFFFFF, len(data))


# ---------------------------------------------------------------- header / setup
def parse_header(d):
    if d[:5] != b"H3SVG":
        raise ValueError("not a Heroes 3 save")
    h = {"major": u32(d, 8), "minor": u32(d, 12)}
    nl = u16(d, 95)  # map name length
    h["name"] = text(d, 97, nl)
    p = 97 + nl
    dl = u16(d, p)
    h["desc"] = text(d, p + 2, dl)
    h["map_difficulty"] = d[p + 2 + dl]
    h.update(size=u32(d, 90), underground=d[94], after_desc=p + 2 + dl)
    return h


def find_setup(d, start):
    """Eight colour bytes (FF not in game, 0A computer, other human), difficulty, .h3m file name."""
    for i in range(start, min(len(d) - 12, start + 4000)):
        cols = d[i:i + 8]
        if any(c not in (0xFF, 0x0A) and c >= 8 for c in cols) or all(c == 0xFF for c in cols):
            continue
        diff = d[i + 8]
        if diff > 4:
            continue
        fn_at = i + 9
        end = -1
        for j in range(fn_at, min(len(d), fn_at + 130)):
            if not (0x20 <= d[j] <= 0x7E):
                break
            if d[j] == 0x2E and d[j + 1:j + 4] in (b"h3m", b"h3c"):
                end = j + 4
                break
        if end < 0:
            continue
        return {"colors_at": i, "colors": list(cols), "difficulty": DIFFICULTIES[diff], "difficulty_raw": diff,
                "file": text(d, fn_at, end - fn_at), "file_end": end}
    return None


def find_human_flags(d, search_from):
    """Eight u32 flags (0/1), u32 current colour (must be human), marker FF 10 at +40 (HotA)."""
    for i in range(search_from, min(len(d) - 42, search_from + 4000) + 1):
        if d[i + 40] != 0xFF or d[i + 41] != 0x10:
            continue
        flags = [u32(d, i + 4 * c) for c in range(8)]
        if any(f not in (0, 1) for f in flags):
            continue
        cur = u32(d, i + 32)
        if 0 <= cur < 8 and flags[cur] == 1:
            return {"at": i, "human": flags, "current": cur}
    return None


# ---------------------------------------------------------------- players
def find_players(d):
    """HotA: stride 149, marker 10 00 00 00 at +142, colour+1 at +148, resources i32 x7 at +97."""
    STRIDE, MARK, COLOR, RES = 149, 142, 148, 97

    def shape(p):
        if d[p + MARK:p + MARK + 4] != b"\x10\x00\x00\x00":
            return False
        return all(i32(d, p + RES + 4 * r) >= 0 for r in range(7))

    def run(p):
        cols, prev = [], 0
        while p + len(cols) * STRIDE + STRIDE <= len(d):
            s = p + len(cols) * STRIDE
            if not shape(s):
                break
            c = d[s + COLOR]
            if c == 0 or not (1 <= c <= 8):
                c = prev + 1
            if c <= prev or c > 8:
                break
            prev = c
            cols.append(c)
        return cols

    best, best_at = [], -1
    for p in range(len(d) - STRIDE):
        if d[p + MARK] != 0x10 or d[p + COLOR] == 0:
            continue
        r = run(p)
        if len(r) > len(best):
            best, best_at = r, p
    return best_at, best, STRIDE


def parse_player(d, p):
    r = {"at": p}
    r["heroes_n"] = d[p]
    r["selected_hero"] = d[p + 1]
    r["heroes"] = [d[p + 2 + i] for i in range(8)]
    r["tavern"] = [d[p + 10], d[p + 11]]
    r["towns_n"] = d[p + 23]
    r["selected_town"] = d[p + 24]
    r["towns"] = [d[p + 25 + i] for i in range(72)]
    r["res"] = {n: i32(d, p + 97 + 4 * i) for i, n in enumerate(RESOURCES)}
    return r


def find_date(d, search_from):
    """day/week/month u16 followed by 32 zero bytes, 11 bytes after a run of 215 0xFF bytes (the second
    hero table). Exactly one such place in every save seen."""
    run = b"\xff" * N_HEROES
    p = d.find(run, max(0, search_from - N_HEROES - 11))
    while p >= 0:
        i = p + N_HEROES + 11
        day, week, month = u16(d, i), u16(d, i + 2), u16(d, i + 4)
        if 1 <= day <= 7 and 1 <= week <= 4 and month >= 1 and not any(d[i + 6:i + 38]):
            return {"at": i, "day": day, "week": week, "month": month}
        p = d.find(run, p + 1)
    return None


# ---------------------------------------------------------------- towns
def find_towns(d, search_from, faction_codes):
    """Town record: owner@0, built_today@1, faction@3, x/y/z@4..6, garrison 7x(i32 type, i32 count)@9/@37,
    garrisoned hero@65, visiting hero@66, guild level@67, name len u16@69, name@71. From the end of the
    name: creatures available 7xu16@0 and upgraded 7xu16@14, guild spell counts@84, building masks
    u64 @89 (visible), @97 (built), @105 (enabled), guild spell lists @113 (5 x 24 bytes).
    In HotA 1.8 496 bytes follow the name."""
    towns, minimum = [], 0
    i = search_from + 65
    while i + 71 < len(d):
        if d[i + 2] > 5:
            i += 1
            continue
        start = i - 65
        if start < minimum:
            i += 1
            continue
        length = u16(d, i + 4)
        name_end = start + 71 + length
        if not (0 < length <= 48) or name_end + 233 > len(d):
            i += 1
            continue
        ok = (d[start] < 8 or d[start] == 0xFF) and d[start + 1] <= 1 and d[start + 3] in faction_codes
        ok = ok and all(0x20 <= d[start + 71 + k] <= 0x7E for k in range(length))
        for s in range(7):
            t, c = i32(d, start + 9 + 4 * s), i32(d, start + 37 + 4 * s)
            ok = ok and (t == -1 or 0 <= t <= 255) and c >= 0
        ok = ok and all(d[name_end + 84 + lv] <= 8 for lv in range(5))
        if not ok:
            i += 1
            continue
        end = name_end + 233
        towns.append(parse_town(d, start, end, length))
        minimum = name_end + 496
        i = end - 1
    return towns


def parse_town(d, start, end, length):
    t = {"at": start, "end": end, "owner": d[start], "built_today": d[start + 1], "faction": d[start + 3],
         "x": d[start + 4], "y": d[start + 5], "z": d[start + 6], "shipyard": (d[start + 7], d[start + 8]),
         "garrison": [(i32(d, start + 9 + 4 * s), i32(d, start + 37 + 4 * s)) for s in range(7)],
         "garrison_hero": d[start + 65], "visiting_hero": d[start + 66], "guild_level": d[start + 67],
         "name": text(d, start + 71, length)}
    ne = start + 71 + length
    t["available"] = [u16(d, ne + 2 * s) for s in range(7)]
    t["available_up"] = [u16(d, ne + 14 + 2 * s) for s in range(7)]
    t["spell_counts"] = list(d[ne + 84:ne + 89])
    t["visible"] = u64(d, ne + 89)
    t["built"] = u64(d, ne + 97)
    t["enabled"] = u64(d, ne + 105)
    t["guild_spells"] = [[i32(d, ne + 113 + 24 * lv + 4 * k) for k in range(6)] for lv in range(5)]
    return t


# ---------------------------------------------------------------- mines and dwellings
def valid_guard(d, at):
    for s in range(7):
        t, c = u32(d, at + 4 * s), u32(d, at + 28 + 4 * s)
        if t == 0xFFFFFFFF:
            if c != 0:
                return False
        elif t > 0x1FF or not (0 < c <= 1_000_000):
            return False
    return True


def valid_pos(d, at):
    return d[at] <= 254 and d[at + 1] <= 254 and d[at + 2] <= 1


def valid_owner(v):
    return v == 0xFF or v < 8


def find_mines_dwellings(d):
    """u32 count + 62-byte owner/guard records (mines), then u16 count + 75-byte generator records."""
    cands = []
    n = len(d)
    for header in range(n - 6):
        count = u32(d, header)
        start = header + 4
        if not (0 < count <= (n - start) // 62):
            continue
        if all(valid_owner(d[r]) and valid_pos(d, r + 59) and d[r + 2] <= 1 and valid_guard(d, r + 3)
               for r in (start + i * 62 for i in range(count))):
            end = start + count * 62
            if end + 2 > n:
                continue
            gcount = u16(d, end)
            gstart = end + 2
            ok = gcount <= (n - gstart + 1) // 75
            for k in range(gcount):
                r = gstart + k * 75
                ok = ok and valid_owner(d[r]) and 17 <= d[r + 1] <= 20 and valid_pos(d, r + 15) and valid_guard(d, r + 18)
            if ok and gcount:
                cands.append((header, start, count, end, gcount))
    keep = [c for c in cands if not any(o[0] < c[0] and o[3] + 2 + o[4] * 75 >= c[3] + 2 + c[4] * 75
                                        for o in cands if o != c)]
    return keep


def parse_mines(d, table):
    header, start, count, end, gcount = table
    mines = []
    for i in range(count):
        r = start + i * 62
        mines.append({"owner": d[r], "kind": d[r + 1], "abandoned": d[r + 2],
                      "guard": [(u32(d, r + 3 + 4 * s), u32(d, r + 31 + 4 * s)) for s in range(7)],
                      "x": d[r + 59], "y": d[r + 60], "z": d[r + 61]})
    dwellings = []
    for k in range(gcount):
        r = end + 2 + k * 75
        dwellings.append({"owner": d[r], "type": d[r + 1], "creature": d[r + 3], "stock": u32(d, r + 7),
                          "x": d[r + 15], "y": d[r + 16], "z": d[r + 17],
                          "guard": [(u32(d, r + 18 + 4 * s), u32(d, r + 46 + 4 * s)) for s in range(7)]})
    return mines, dwellings


# ---------------------------------------------------------------- map objects
def is_def(d, at, search_end):
    if at < 0 or at + 2 > search_end:
        return False
    length = u16(d, at)
    if not (4 <= length <= 20) or at + 2 + length > search_end:
        return False
    s = d[at + 2:at + 2 + length]
    return all(0x20 <= c <= 0x7E for c in s) and s[-4:].lower() == b".def"


def find_objects(d, search_end):
    """Object definitions (u16 len, *.def name, 33 bytes: object class u16 @26, subtype u16 @28), then a
    u16 count and 5-byte entries (definition index u16, x, y, z). The position of entry i belongs to the
    object whose definition is in entry i+1."""
    first = d.find(b".def", 2, search_end)
    at = -1
    for i in range(first, min(first + 40, search_end)):
        for length in range(4, 21):
            entry = i + 4 - length - 2
            if is_def(d, entry, search_end) and d[entry + 2 + length - 4] == 0x2E:
                at = entry
                break
        if at >= 0:
            break
    if at < 0:
        return [], []
    defs = []
    while is_def(d, at, search_end):
        length = u16(d, at)
        extra = at + 2 + length
        defs.append({"def": text(d, at + 2, length), "class": u16(d, extra + 26), "sub": u16(d, extra + 28)})
        at = extra + 33
    count = u16(d, at)
    objs = []
    p = at + 2
    for _ in range(count):
        if p + 5 > search_end:
            break
        di, x, y, z = u16(d, p), d[p + 2], d[p + 3], d[p + 4]
        if z > 1:
            break
        objs.append((di, x, y, z))
        p += 5
    return defs, objs


def black_markets(d, artifact_ids):
    """u32 count + that many lists of 7 u32 artifact slots (0xFFFFFFFF = sold), in the first 0x6000 bytes."""
    cands = []
    for h in range(0x6000):
        n = u32(d, h)
        if not 2 <= n <= 32 or h + 4 + 28 * n > len(d):
            continue
        lists = [[u32(d, h + 4 + 28 * k + 4 * s) for s in range(7)] for k in range(n)]
        if all(a == 0xFFFFFFFF or a in artifact_ids and a >= 7 for l in lists for a in l):
            stocked = sum(1 for l in lists for a in l if a != 0xFFFFFFFF)
            if stocked >= 4:
                cands.append((stocked, n, h, lists))
    if not cands:
        return -1, []
    best = max(cands, key=lambda c: (c[0], c[1]))
    return best[2], best[3]


def creature_banks(d, start, artifact_ids):
    """uint16 count + variable records: 7 creature types +0 (i32), 7 counts +28 (u32), 7 resources +56
    (gold +56), reward creature +84 (i32), reward count +88 (u8), artifact count +89 (u16), artifacts +91."""
    n = len(d)
    for h in range(start, n - 4):
        cnt = u16(d, h)
        if not 5 <= cnt <= 400:
            continue
        p = h + 2
        ok = True
        recs = []
        for _ in range(cnt):
            if p + 91 > n:
                ok = False
                break
            types = [struct.unpack_from("<i", d, p + 4 * s)[0] for s in range(7)]
            counts = [u32(d, p + 28 + 4 * s) for s in range(7)]
            res = [u32(d, p + 56 + 4 * s) for s in range(7)]
            rcre, rcnt = struct.unpack_from("<i", d, p + 84)[0], d[p + 88]
            nart = u16(d, p + 89)
            if any(t != -1 and not 0 <= t <= 255 for t in types) or nart > 6 or (rcre != -1 and not 0 <= rcre <= 255):
                ok = False
                break
            if any(c > 5_000_000 for c in counts) or any(r > 1_000_000 for r in res):
                ok = False
                break
            arts = [u32(d, p + 91 + 4 * k) for k in range(nart)]
            if any(a != 0xFFFFFFFF and a not in artifact_ids for a in arts):
                ok = False
                break
            recs.append((p, types, counts, res, (rcre, rcnt), arts))
            p = p + 91 + 4 * nart
        if ok and cnt >= 5:
            return h, recs
    return -1, []


def bank_entrances(d, obj_class, nrec):
    """Map cells of creature banks: u16 type (16 bank / 25 utopia), u16 subtype, u16 object index,
    u32 state at +6 whose bits 13..24 hold the bank index; top byte FC = intact, FE = cleared."""
    found = {}
    for p in range(len(d) - 10):
        if u16(d, p) not in (16, 25):
            continue
        oi = u16(d, p + 4)
        if oi >= len(obj_class) or obj_class[oi] not in ("CREATURE_BANK", "DRAGON_UTOPIA"):
            continue
        st = u32(d, p + 6)
        idx = (st >> 13) & 0xFFF
        if idx >= nrec or st & 0x1F != 0x1F or st >> 24 not in (0xFC, 0xFE) or (st >> 5) & 0xFF not in (
                0, 2, 4, 6, 8, 10, 12, 16, 18, 24, 32, 34, 48, 64, 66, 96, 128, 130, 160, 192, 194, 224):
            continue
        found.setdefault(idx, []).append((oi, st, u16(d, p + 2)))
    return found


def onmap_artifacts(d, obj_class, objs, artifact_ids):
    """Artifacts still lying on the map: cells [u16 5][u16 artifact id][u16 object index][u32 0]...
    INFERRED from one game: every remaining cell of this shape named a plausible artifact."""
    out = []
    for p in range(len(d) - 20):
        if u16(d, p) != 5 or u32(d, p + 6) != 0:
            continue
        oi = u16(d, p + 4)
        if oi < len(obj_class) and obj_class[oi] == "ARTIFACT" and u16(d, p + 14) == oi and u16(d, p + 2) in artifact_ids:
            out.append((u16(d, p + 2), tuple(objs[oi][1:])))
    return out


# ---------------------------------------------------------------- heroes
def parse_hero(d, base, stride, i):
    """Hero record of 1160 bytes: a 26-byte header (position...), then the struct from the owner byte."""
    c = base + i * stride
    bio_len = u32(d, c + 22)
    hstart = c - bio_len if 0 < bio_len < 2000 and bio_len != 0xFFFFFFFF else c
    h = {"id": i, "at": c}
    h["x"], h["y"], h["z"] = u16(d, hstart), u16(d, hstart + 2), u16(d, hstart + 4)
    h["on_map"] = d[hstart + 6]
    h["under_type"] = u32(d, c + 11)
    h["under_index"] = u32(d, c + 16)
    h["owner"] = d[c + 26]
    h["morale"], h["luck"] = struct.unpack_from("<bb", d, c + 28)
    h["active_spells"] = list(d[c + 31:c + 36])
    h["portrait"], h["class"] = d[c + 38], d[c + 37]
    h["dest"] = (i32(d, c + 45), i32(d, c + 49), u16(d, c + 53))
    h["town_idx"] = u16(d, c + 51)
    h["move_max"], h["move_left"], h["exp"] = u32(d, c + 57), u32(d, c + 61), u32(d, c + 65)
    h["skills_n"] = u32(d, c + 69)
    h["mana_left"] = u16(d, c + 73)
    h["level"] = d[c + 75]
    h["army"] = [(u32(d, c + 139 + 4 * s), u32(d, c + 167 + 4 * s)) for s in range(7)]
    h["name"] = text(d, c + 195, 13).split("\0")[0]
    h["skill_levels"] = list(d[c + 208:c + 238])
    h["skill_slots"] = list(d[c + 1118:c + 1148])
    h["attack"], h["defense"], h["power"], h["knowledge"] = d[c + 264], d[c + 265], d[c + 266], d[c + 267]
    h["spells_book"] = [k for k in range(70) if d[c + 268 + k]]
    h["spells_avail"] = [k for k in range(70) if d[c + 338 + k]]
    h["asleep"] = d[c + 1087]
    h["flags1088"] = d[c + 1088]
    h["moved"] = d[c + 1095]
    return h


def find_hero_table(d, last_town_at):
    """The hero table follows the last town: find base and stride by the hero id at +36 of each record."""
    for stride in range(1100, 1300):
        for base in range(last_town_at, min(last_town_at + 1500, len(d) - N_HEROES * stride)):
            if d[base + 36] != 0 or d[base + stride + 36] != 1:
                continue
            if all(d[base + i * stride + 36] == i for i in range(N_HEROES)) and \
                    all(d[base + i * stride + 26] in (0xFF, 0, 1, 2, 3, 4, 5, 6, 7) for i in range(N_HEROES)) and \
                    all(0x20 <= d[base + i * stride + 195] <= 0x7E for i in range(N_HEROES)):
                return base, stride
    raise ValueError("hero table not found: unsupported save format")


class Save:
    """A parsed save. `data` is the uncompressed bytearray; edits modify it and are written with write()."""

    def __init__(self, path):
        self.path = str(path)
        self.raw = open(self.path, "rb").read()
        self.data = bytearray(inflate(self.raw))
        self.game = gamedata.shared()
        self.parse()

    # -- locating: every block is found by signature (references/format.md)
    def parse(self):
        d = self.data
        self.header = parse_header(d)
        self.setup = find_setup(d, self.header["after_desc"])
        if not self.setup:
            raise ValueError("game setup not found: unsupported save format")
        self.human_flags = find_human_flags(d, self.setup["file_end"])
        at, cols, stride = find_players(d)
        if at < 0 or not cols:
            raise ValueError("player records not found: unsupported save format")
        self.players = [parse_player(d, at + i * stride) for i in range(8)]
        self.players_at = at
        self.date = find_date(d, at + 8 * stride)
        self.obelisks = None
        for p in range(at - 3, at - 128, -1):  # 00 00 00, u16 count, flags; 32 zero bytes before Red's struct
            n = u16(d, p)
            if 0 < n <= 64 and p + 2 + n == at - 32 and not any(d[p - 3:p]):
                self.obelisks = {"count": n, "flags": list(d[p + 2:p + 2 + n])}
                break
        self.towns = find_towns(d, self.setup["file_end"], set(range(12)))
        if not self.towns:
            raise ValueError("towns not found: unsupported save format")
        self.hero_base, self.hero_stride = find_hero_table(d, self.towns[-1]["at"])
        self.heroes = [parse_hero(d, self.hero_base, self.hero_stride, i) for i in range(N_HEROES)]
        self.mines, self.dwellings = [], []
        tables = find_mines_dwellings(d)
        self.mines_at = tables[0][0] if tables else -1
        if tables:
            self.mines, self.dwellings = parse_mines(d, tables[0])
        self.defs, self.objects = find_objects(d, self.players_at)
        self.obj_class = [self.game.objects.get(self.defs[self.objects[i + 1][0]]["class"]) if i + 1 < len(self.objects)
                          else None for i in range(len(self.objects))]
        return self

    def class_of(self, i):
        return self.obj_class[i] if 0 <= i < len(self.obj_class) else None

    def write(self, dst):
        open(dst, "wb").write(gzip_bytes(self.raw[:10] if self.raw[:2] == b"\x1f\x8b" else b"", self.data))

    # -- helpers
    def day_number(self):
        dt = self.date
        return (dt["month"] - 1) * 28 + (dt["week"] - 1) * 7 + dt["day"] if dt else None

    def hero(self, name):
        for h in self.heroes:
            if h["name"] == name:
                return h
        close = difflib.get_close_matches(name, [h["name"] for h in self.heroes], n=1)
        raise KeyError("no hero named %r%s" % (name, " (did you mean %s?)" % close[0] if close else ""))
    def town(self, name):
        for t in self.towns:
            if t["name"] == name:
                return t
        raise KeyError("no town named %r; towns: %s" % (name, ", ".join(t["name"] for t in self.towns)))

    def town_of(self, h):
        return next((t for t in self.towns if h["id"] in (t["visiting_hero"], t["garrison_hero"])), None)

    def artifacts(self, h):
        """[(slot label or None for the backpack, raw 8 bytes)] of everything a hero carries."""
        c = h["at"]
        out = []
        for k in range(19):
            raw = bytes(self.data[c + 408 + 8 * k:c + 416 + 8 * k])
            if u16(raw, 0) != 0xFFFF:
                out.append((HERO_SLOTS[k], raw))
        for k in range(64):
            raw = bytes(self.data[c + 560 + 8 * k:c + 568 + 8 * k])
            if u16(raw, 0) != 0xFFFF:
                out.append((None, raw))
        return out
