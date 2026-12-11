"""Game tables bundled in data/ (sources and licences: THIRD_PARTY_NOTICES.md).

The save stores ids, not names: these tables turn ids into names and numbers.
"""
import collections
import json
import os
import struct

DATA_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data"))
_cache = {}


def load(name):
    if name not in _cache:
        with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
            _cache[name] = json.load(f)
    return _cache[name]


class GameData:
    def __init__(self):
        self.artifacts = load("artifacts.json")  # name -> {id, slots, bonus, cost, parts, tome}
        self.artifact_by_id = {a["id"]: n for n, a in self.artifacts.items()}
        self.slots_of = {n: a["slots"] for n, a in self.artifacts.items() if a["slots"]}
        self.bonus = {n: a["bonus"] for n, a in self.artifacts.items() if "bonus" in a}
        self.cost = {n: (a.get("cost") or 0) for n, a in self.artifacts.items()}
        self.combos = {n: a["parts"] for n, a in self.artifacts.items() if "parts" in a}
        self.tomes = {n: a["tome"] for n, a in self.artifacts.items() if "tome" in a}
        self.creatures = {int(k): v for k, v in load("creatures.json").items()}
        self.spells = load("spells.json")  # name -> {id, level, school}
        self.spell_by_id = {s["id"]: n for n, s in self.spells.items()}
        h = load("heroes.json")
        self.hero_classes = {int(k): v for k, v in h["classes"].items()}
        self.factions = {int(k): v for k, v in h["factions"].items()}  # town faction code -> id
        self.skills = h["skills"]
        self.objects = {int(k): v for k, v in load("objects.json").items()}  # object class id -> name
        bits = collections.defaultdict(dict)  # faction code -> building bit -> building
        for b in load("buildings.json"):
            if b["faction"] is None:
                for fc in range(12):
                    if self.factions[fc] not in b["except"]:
                        bits[fc][b["code"]] = b
            else:
                fc = next(k for k, v in self.factions.items() if v == b["faction"])
                bits[fc][b["code"]] = b
        self.bits = bits
        fac_cre = collections.defaultdict(dict)  # faction id -> tier -> [base, upgraded...]
        for c in sorted(self.creatures.values(), key=lambda c: (c["pos"] is None, c["pos"] or 0)):  # base, then upgrades
            if c["faction"] in self.factions.values():
                lst = fac_cre[c["faction"]].setdefault(c["tier"], [])
                lst.insert(0 if c["base"] else len(lst), c["name"])
        self.fac_cre = fac_cre

    def creature_value(self, code):
        c = self.creatures.get(code)
        return (c or {}).get("value") or 0

    def army_value(self, army):
        """AI value of [(creature id, count)]: the game's own army-strength measure."""
        return sum(self.creature_value(t) * n for t, n in army if t not in (0, 0xFFFFFFFF))

    def army_str(self, army):
        total, parts = 0, []
        for t, n in army:
            if t in (0xFFFFFFFF, 0) or not n:
                continue
            c = self.creatures.get(t)
            total += self.creature_value(t) * n
            parts.append("%s %d%s" % (c["name"] if c else "?%d" % t, n, "" if c and c["value"] is not None else "(?!)"))
        return total, "; ".join(parts)

    def artifact_name(self, raw):
        """Name of an 8-byte artifact entry, scrolls as 'Scroll of <spell>'; None for an empty slot."""
        a, b, c = struct.unpack("<HHI", raw)
        if a == 0xFFFF:
            return None
        if a == 1:
            sp = (c & 0xFFFF) if c != 0xFFFFFFFF else b
            return "Scroll of %s" % self.spell_by_id.get(sp, "?%d" % sp)
        return self.artifact_by_id.get(a, "?%d" % a)

    def spells_of_school(self, school):
        return [n for n, s in self.spells.items() if school in s["school"]]


_shared = None


def shared():
    """One GameData per process: the tables never change."""
    global _shared
    if _shared is None:
        _shared = GameData()
    return _shared
