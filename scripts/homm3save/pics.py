"""Pictures: where the missing artifact parts are, the sets with their icons, hero inventories.

Needs Pillow (pip install Pillow). Artifact icons are read from the player's own game folder
(Data/H3ab_bmp.lod of a Horn of the Abyss installation) when a picture is made: nothing from the
game ships with this skill. Icons exist for the classic artifacts only; combinations added by HotA
and its new artifacts get a placeholder with their initials.
"""
import glob
import os
import struct
import zlib

from . import locate
from .edit import GROUPS, SLOTS, Hero
from .sources import analyze

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = ImageDraw = ImageFont = None

BG = (250, 247, 238)
FG, MUTED, GRID, SLOT, RESERVED = "#1b1b1b", "#8a8a8a", "#ddd8cc", "#ece6d8", "#dcebdf"
OWN, FOE, ART, SHOP, BANK, LINK, WHITE = "#1e8a4c", "#c0392b", "#2f6fd6", "#b07a00", "#7a3fa2", "#d07a2f", "#ffffff"
RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS", 1) if Image else None
TEXT = {
    "en": dict(surface="Surface", underground="Underground", own_hero="your hero (army value, thousands)",
               foe_hero="other hero (needed parts carried)", onmap="artifact on the ground (large = needed)",
               market="Black Market (yellow = needed parts in stock)", bank="creature bank or Dragon Utopia with a needed part",
               gate="subterranean gate", monolith="two-way monolith", town_own="your town", town_other="enemy town",
               town_neutral="neutral town", market_n="market: %d", guards="guards: %s", yours="yours: %s", of="of",
               none="no known source", note="green frame: part owned (by whom); red: where to get it. On the ground: read from the save, check in game.",
               kinds=dict(enemy="enemy", market="market", bank="bank", onmap="on the ground*"),
               backpack="backpack", army="army value %dk", class_level="%s, level %d"),
    "ru": dict(surface="Земля", underground="Подземелье", own_hero="ваш герой (число — сила армии, тыс.)",
               foe_hero="герой противника (число — нужные части у него)", onmap="артефакт на земле (крупный — нужный)",
               market="Black Market (жёлтый — с нужными частями)", bank="нетронутый банк / Утопия с нужной частью",
               gate="подземный проход", monolith="двусторонний монолит", town_own="ваш город", town_other="город противника",
               town_neutral="нейтральный город", market_n="рынок: %d", guards="охрана: %s", yours="есть: %s", of="из",
               none="неизвестно где", note="зелёная рамка — часть уже у вас (у кого); красная — где взять. На земле — по данным сейва, сверьте на месте.",
               kinds=dict(enemy="у противника", market="рынок", bank="банк", onmap="на земле*"),
               backpack="рюкзак", army="сила армии %dk", class_level="%s, уровень %d"),
}

# ---------------------------------------------------------------- fonts and small drawing helpers
FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", "/System/Library/Fonts", "/Library/Fonts",
             os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
FONT_NAMES = ["DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf", "FreeSans.ttf", "NotoSans-Regular.ttf", "Verdana.ttf"]
FONT_NAMES_BOLD = ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "Arial-Bold.ttf", "FreeSansBold.ttf"]
_fonts = {}


def font(size, bold=False):
    """A TrueType font found on the machine, or the small built-in one."""
    key = (size, bold)
    if key not in _fonts:
        face = None
        for base in FONT_DIRS:
            for name in FONT_NAMES_BOLD if bold else FONT_NAMES:
                face = next(iter(sorted(glob.glob(os.path.join(base, "**", name), recursive=True))), None)
                if face:
                    break
            if face:
                break
        try:
            _fonts[key] = ImageFont.truetype(face, size) if face else ImageFont.load_default(size)
        except TypeError:  # Pillow before 10.1 has no scalable built-in font
            _fonts[key] = ImageFont.load_default()
    return _fonts[key]


def text(dr, x, y, s, f, fill, ha="l", va="baseline"):
    """Text aligned by hand: 'l', 'c' or 'r' horizontally, 'baseline', 'top' or 'middle' vertically."""
    w = dr.textlength(s, font=f)
    x0, y0, x1, y1 = f.getbbox(s)
    x -= w / 2 if ha == "c" else w if ha == "r" else 0
    y -= f.getmetrics()[0] if va == "baseline" else (y0 + y1) / 2 if va == "middle" else 0
    dr.text((x, y), s, font=f, fill=fill)
    return x + x0, y + y0, x + x1, y + y1


def wrap(dr, s, f, width, lines=2):
    """Words wrapped to width; longer texts end with ' ...'."""
    out, cur = [], ""
    for word in s.split():
        if cur and dr.textlength(cur + " " + word, font=f) > width:
            out.append(cur)
            cur = word
        else:
            cur = (cur + " " + word).strip()
    out.append(cur)
    if len(out) > lines:
        last = out[lines - 1]
        while last and dr.textlength(last + " ...", font=f) > width:
            last = last[:-1]
        out = out[:lines]
        out[-1] = last.rstrip(" ,;") + " ..."
    return out


def initials(name):
    return "".join(w[0] for w in name.replace("'", "").split() if w[0].isalpha())[:3].upper()


# ---------------------------------------------------------------- icons from the game folder
class Icons:
    """Artifact icons out of the game's Data/H3ab_bmp.lod, read on demand and cached.
    Icon file index = artifact id - 5 (spell book and scroll are 0 and 1); ids 2-6 and 132+ have none here."""

    def __init__(self, game_dir):
        self.path = os.path.join(game_dir, "Data", "H3ab_bmp.lod")
        with open(self.path, "rb") as f:
            head = f.read(92)
            if head[:4] != b"LOD\0":
                raise ValueError("%s is not a Heroes 3 archive" % self.path)
            raw = f.read(32 * struct.unpack_from("<I", head, 8)[0])
        self.fat = {}
        for i in range(len(raw) // 32):
            name = raw[32 * i:32 * i + 16].split(b"\0")[0].decode("latin1").lower()
            self.fat[name] = struct.unpack_from("<IIII", raw, 32 * i + 16)
        self.cache = {}

    def has(self, artifact_id):
        return self._index(artifact_id) is not None and "boart%03d.pcx" % self._index(artifact_id) in self.fat

    @staticmethod
    def _index(artifact_id):
        """Icon file number: spell book 0, scroll 1, other artifacts id - 5 (ids 7-131); None without an icon."""
        if artifact_id is None:
            return None
        if artifact_id in (0, 1):
            return artifact_id
        return artifact_id - 5 if 7 <= artifact_id <= 131 else None

    def get(self, artifact_id):
        """58x64 RGBA image, opaque: the striped backdrop of the game's inventory is part of every
        icon. None when the game has no icon for this artifact."""
        idx = self._index(artifact_id)
        if idx is None:
            return None
        key = "boart%03d.pcx" % idx
        if key not in self.fat:
            return None
        if key not in self.cache:
            off, us, _fl, cs = self.fat[key]
            with open(self.path, "rb") as f:
                f.seek(off)
                data = f.read(cs)
            if cs != us:
                data = zlib.decompress(data)
            size, wd, ht = struct.unpack_from("<III", data, 0)
            pal = Image.frombytes("P", (wd, ht), data[12:12 + size])
            pal.putpalette([c for k in range(256) for c in data[12 + size:12 + size + 768][3 * k:3 * k + 3]])
            mask = Image.frombytes("L", (wd, ht), bytes(255 if v else 0 for v in pal.tobytes()))
            icon = Image.new("RGBA", (wd, ht), (0, 0, 0, 0))
            icon.paste(pal.convert("RGBA"), mask=mask)
            self.cache[key] = icon
        return self.cache[key]


def paste_icon(img, dr, icons, game, name, box):
    """Artifact `name` fitted into box (x0, y0, x1, y1): its icon, or a placeholder with the initials
    (for combinations without an icon: up to four of its parts in miniature)."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    aid = game.artifacts.get(name, {}).get("id")
    icon = icons.get(aid) if icons else None
    if icon is not None:
        k = min(w / icon.width, h / icon.height)
        im = icon.resize((max(1, round(icon.width * k)), max(1, round(icon.height * k))), RESAMPLE)
        img.paste(im, (x0 + (w - im.width) // 2, y0 + (h - im.height) // 2), im)
        return True
    dr.rectangle([x0 + 2, y0 + 2, x1 - 2, y1 - 2], fill=SLOT, outline=MUTED)
    parts = [icons.get(game.artifacts.get(p, {}).get("id")) for p in game.combos.get(name, [])] if icons else []
    parts = [p for p in parts if p is not None][:4]
    if parts:
        sw, sh = w // 2 - 6, h // 2 - 6
        for k, sub in enumerate(parts):
            sm = sub.resize((sw, sh), RESAMPLE)
            img.paste(sm, (x0 + 4 + (k % 2) * (sw + 4), y0 + 4 + (k // 2) * (sh + 4)), sm)
    else:
        text(dr, (x0 + x1) / 2, (y0 + y1) / 2, initials(name), font(max(10, h // 4), True), MUTED, "c", "middle")
    return False


# ---------------------------------------------------------------- map of the sources
class Labels:
    """Text labels that slide down (then up) until they overlap nothing already placed."""

    def __init__(self, dr, top, bottom):
        self.dr, self.top, self.bottom, self.boxes = dr, top, bottom, []

    def hit(self, x0, y, w, ascent, descent, ignore):
        return any(i != ignore and not (x0 + w < a or x0 > c or y - ascent > d or y + descent < b)
                   for i, (a, b, c, d) in enumerate(self.boxes))

    def block(self, x0, y0, x1, y1):
        """Keep labels off a map marker; the number returned lets the marker's own label through."""
        self.boxes.append((x0, y0, x1, y1))
        return len(self.boxes) - 1

    def place(self, s, x, y, f, fill, right=False, ignore=None):
        w = self.dr.textlength(s, font=f) + 2
        ascent, descent = f.getmetrics()
        x0 = x - w if right else x
        if y > self.bottom - descent:
            y -= ascent + descent + 12
        while self.hit(x0, y, w, ascent, descent, ignore) and y + descent < self.bottom:
            y += ascent + 2
        if self.hit(x0, y, w, ascent, descent, ignore):
            y -= ascent + descent + 8
            while self.hit(x0, y, w, ascent, descent, ignore) and y - ascent > self.top:
                y -= ascent + 2
        self.boxes.append((x0, y - ascent, x0 + w, y + descent))
        text(self.dr, x0, y, s, f, fill)


def where_map(save, player, lang="en"):
    """Both map levels with towns, heroes, artifacts on the ground, Black Markets and creature banks.
    Markers are drawn first and keep the labels off; a label may sit on its own marker's cell."""
    game = save.game
    T = TEXT[lang]
    A = analyze(save, player)
    S = A["scan"]
    needed = {p for info in A["combos"].values() if not info["carrier"] for p, holders, _src in info["parts"] if not holders}
    N, px = save.header["size"], 6
    levels = [0, 1] if save.header["underground"] else [0]
    PW, LEFT, TOP, GAP = N * px, 56, 64, 130
    img = Image.new("RGB", (LEFT + len(levels) * PW + (len(levels) - 1) * GAP + 30, TOP + PW + 120), BG)
    dr = ImageDraw.Draw(img)
    title, label, small = font(20, True), font(13, True), font(12)
    for k, lv in enumerate(levels):
        ox = LEFT + k * (PW + GAP)

        def P(x, y):
            return ox + x * px, TOP + y * px

        text(dr, ox, TOP - 42, "%s · %d×%d" % (T["surface" if lv == 0 else "underground"], N, N), title, FG, va="top")
        dr.rectangle([ox, TOP, ox + PW, TOP + PW], outline=GRID)
        for g in range(24, N, 24):
            dr.line([ox + g * px, TOP, ox + g * px, TOP + PW], fill=GRID)
            dr.line([ox, TOP + g * px, ox + PW, TOP + g * px], fill=GRID)
        for g in range(0, N + 1, 48):
            text(dr, ox + g * px, TOP + PW + 6, str(g), small, MUTED, "c", "top")
            text(dr, ox - 6, TOP + g * px, str(g), small, MUTED, "r", "middle")
        labels = Labels(dr, TOP + 10, TOP + PW - 6)
        marks = []  # (text, x, y, font, fill, to the left of x, own marker box)
        for i in range(len(save.objects) - 1):
            c = save.class_of(i)
            _di, x, y, z = save.objects[i]
            if z != lv:
                continue
            cx, cy = P(x, y)
            if c == "SUBTERRANEAN_GATE":
                dr.line([cx, cy - 6, cx + 6, cy, cx, cy + 6, cx - 6, cy, cx, cy - 6], fill=LINK, width=2)
            elif c == "MONOLITH_TWO_WAY":
                dr.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], outline=LINK, width=2)
        for t in save.towns:
            if t["z"] != lv:
                continue
            cx, cy = P(t["x"], t["y"])
            col = OWN if t["owner"] == player else FOE if t["owner"] != 255 else MUTED
            dr.rectangle([cx - 5, cy - 5, cx + 5, cy + 5], fill=col)
            left = cx > ox + PW * 0.6
            marks.append((t["name"], cx - 9 if left else cx + 9, cy + 4, small, MUTED, left,
                          labels.block(cx - 8, cy - 8, cx + 8, cy + 8)))
        for name, p in S["onmap"]:
            if p[2] != lv:
                continue
            cx, cy = P(p[0], p[1])
            r = 5 if name in needed else 2.6
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ART)
            box = labels.block(cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2)
            if name in needed:
                marks.append((name, cx, cy + r + 9, label, ART, cx > ox + PW * 0.72, box))
        for mpos, stock in S["markets"]:
            if not mpos or mpos[2] != lv:
                continue
            cx, cy = P(mpos[0], mpos[1])
            hits = sum(1 for a in stock if a in needed)
            dr.polygon([(cx, cy - 7), (cx + 7, cy), (cx, cy + 7), (cx - 7, cy)], fill="#ffd966" if hits else WHITE, outline=SHOP)
            box = labels.block(cx - 9, cy - 9, cx + 9, cy + 9)
            if hits:
                marks.append((T["market_n"] % hits, cx, cy + 20, label, SHOP, cx > ox + PW * 0.55, box))
        for b in S["banks"]:
            if b["cleared"] or b["pos"][2] != lv or not any(a in needed for a in b["arts"]):
                continue
            cx, cy = P(b["pos"][0], b["pos"][1])
            dr.polygon([(cx, cy + 7), (cx - 7, cy - 7), (cx + 7, cy - 7)], fill=BANK)
            box = labels.block(cx - 9, cy - 9, cx + 9, cy + 9)
            marks.append((T["guards"] % " + ".join("%s x%d" % g for g in b["guards"][:2]), cx, cy + 20, label, BANK,
                          cx > ox + PW * 0.45, box))
        for h in save.heroes:
            if h["owner"] == 255 or h["z"] != lv:
                continue
            cx, cy = P(h["x"], h["y"])
            if any(t["z"] == lv and t["x"] == h["x"] and t["y"] == h["y"] for t in save.towns):
                cx, cy = cx + 7, cy - 7
            own = h["owner"] == player
            col, r = (OWN, 9) if own else (FOE, 7)
            dr.polygon([(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)], fill=col, outline=WHITE)
            box = labels.block(cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1)
            value = game.army_value(h["army"]) // 1000
            if own:
                marks.append(("%s %dk" % (h["name"], value), cx, cy - r - 4, label, col, cx > ox + PW * 0.6, box))
            else:
                carried = len(A["carried"].get(h["name"], set()) & needed)
                marks.append(("%s %dk: %d" % (h["name"], value, carried) if carried else h["name"], cx, cy - r - 4, label, col,
                              True, box))
        for s, x, y, f, fill, left, box in marks:
            labels.place(s, x, y, f, fill, right=left, ignore=box)

    def triangle(x, y, col, r):
        dr.polygon([(x, y - r), (x - r, y + r), (x + r, y + r)], fill=col, outline=WHITE)

    def diamond(x, y, fill, outline):
        dr.polygon([(x, y - 7), (x + 7, y), (x, y + 7), (x - 7, y)], fill=fill, outline=outline)

    legend = [(lambda x, y: triangle(x, y, OWN, 9), T["own_hero"]), (lambda x, y: triangle(x, y, FOE, 7), T["foe_hero"]),
              (lambda x, y: (dr.ellipse([x - 5, y - 5, x + 5, y + 5], fill=ART), dr.ellipse([x + 10, y - 2, x + 15, y + 3], fill=ART)),
               T["onmap"]),
              (lambda x, y: diamond(x, y, "#ffd966", SHOP), T["market"]), (lambda x, y: dr.polygon([(x, y + 7), (x - 7, y - 7), (x + 7, y - 7)], fill=BANK), T["bank"]),
              (lambda x, y: dr.line([x, y - 6, x + 6, y, x, y + 6, x - 6, y, x, y - 6], fill=LINK, width=2), T["gate"]),
              (lambda x, y: dr.ellipse([x - 5, y - 5, x + 5, y + 5], outline=LINK, width=2), T["monolith"]),
              (lambda x, y: dr.rectangle([x - 5, y - 5, x + 5, y + 5], fill=OWN), T["town_own"]),
              (lambda x, y: dr.rectangle([x - 5, y - 5, x + 5, y + 5], fill=FOE), T["town_other"]),
              (lambda x, y: dr.rectangle([x - 5, y - 5, x + 5, y + 5], fill=MUTED), T["town_neutral"])]
    x, y = LEFT, TOP + PW + 44
    for symbol, s in legend:
        w = dr.textlength(s, font=small)
        if x + 26 + w > img.width - 10:
            x, y = LEFT, y + 26
        symbol(x + 8, y - 4)
        text(dr, x + 26, y, s, small, FG)
        x += 26 + w + 30
    return img


# ---------------------------------------------------------------- sheets with icons
def parts_sheet(save, player, icons=None, lang="en"):
    """One block per combination that is not assembled yet: every part with its icon, green when it is
    owned (and by whom), red with the kinds of sources otherwise. None when everything is assembled."""
    T = TEXT[lang]
    game = save.game
    A = analyze(save, player)
    rows = [(combo, info) for combo, info in A["combos"].items() if not info["carrier"]]
    if not rows:
        return None
    CW, CH, PER = 190, 168, 9
    img = Image.new("RGB", (20 + PER * CW, 34 + len(rows) * (CH + 46) + 40), BG)
    dr = ImageDraw.Draw(img)
    title, name_f, small = font(17, True), font(13), font(12)
    y = 12
    for combo, info in rows:
        owned = sum(1 for _p, holders, _s in info["parts"] if holders)
        text(dr, 14, y, "%s  (%d %s %d)" % (combo, owned, T["of"], len(info["parts"])), title, FG, va="top")
        y += 26
        for k, (part, holders, src) in enumerate(info["parts"]):
            x = 14 + k * CW
            paste_icon(img, dr, icons, game, part, (x + 2, y + 2, x + 60, y + 66))
            col = OWN if holders else FOE
            for li, line in enumerate(wrap(dr, part, name_f, CW - 12)):
                text(dr, x + 2, y + 74 + li * 17, line, name_f, FG, va="top")
            kinds = []
            for kind, _t in src:
                if kind not in kinds:
                    kinds.append(kind)
            status = T["yours"] % ", ".join(holders) if holders else ", ".join(T["kinds"][k] for k in kinds) or T["none"]
            for li, line in enumerate(wrap(dr, status, small, CW - 14, 2)):
                text(dr, x + 2, y + CH - 40 + li * 15, line, small, col, va="top")
            dr.rectangle([x, y, x + CW - 8, y + CH - 6], outline=col, width=2)
        y += CH + 46
    text(dr, 14, y + 2, T["note"], small, MUTED, va="top")
    return img


SLOT_POS = {0: (2, 0), 1: (0, 0), 3: (4, 0), 4: (0, 1), 5: (1, 1), 2: (2, 1), 6: (3, 1), 7: (4, 1),
            9: (0, 2), 10: (1, 2), 8: (2, 2), 11: (3, 2), 12: (4, 2), 18: (0, 3), 13: (1, 3), 14: (2, 3),
            15: (3, 3), 16: (4, 3), 17: (2, 4)}


def gear_sheet(save, heroes, icons=None, lang="en"):
    """One card per hero: the 19 worn slots in a paper-doll layout and the 64 backpack cells."""
    T = TEXT[lang]
    game = save.game
    CW, CH, COLS = 660, 430, 2
    rows = (len(heroes) + COLS - 1) // COLS
    img = Image.new("RGB", (20 + COLS * CW + (COLS - 1) * 16, 20 + rows * (CH + 16)), BG)
    dr = ImageDraw.Draw(img)
    name_f, small = font(17, True), font(13)
    for n, h in enumerate(heroes):
        ox, oy = 20 + (n % COLS) * (CW + 16), 20 + (n // COLS) * (CH + 16)
        H = Hero(h, save.data, game)
        text(dr, ox, oy, h["name"], name_f, FG, va="top")
        text(dr, ox, oy + 26, "%s · A/D/P/K %d/%d/%d/%d · %s" % (
            T["class_level"] % (game.hero_classes.get(h["class"], {}).get("name", "?"), h["level"]),
            h["attack"], h["defense"], h["power"], h["knowledge"], T["army"] % (game.army_value(h["army"]) // 1000)), small, MUTED, va="top")
        reserved = set()  # empty slots held by combinations: the first free ones of the group
        for g, n in zip(GROUPS, H.res):
            reserved.update([j for j, s in enumerate(SLOTS) if s == g and H.empty(H.slots[j])][:n])
        for k, (c, r) in SLOT_POS.items():
            x, y = ox + 16 + c * 64, oy + 54 + r * 70
            box = (x + 2, y + 2, x + 60, y + 66)
            nm = H.name_of(H.slots[k])
            if nm is None:
                taken = k in reserved
                dr.rectangle(box, fill=RESERVED if taken else None, outline=SLOT)
            else:
                paste_icon(img, dr, icons, game, nm, box)
        bx, by = ox + 16 + 5 * 64 + 34, oy + 74
        text(dr, bx, oy + 52, T["backpack"], small, MUTED, va="top")
        for j in range(64):
            x, y = bx + (j % 8) * 33, by + (j // 8) * 35
            nm = H.name_of(H.pack[j])
            if nm is None:
                dr.rectangle([x, y, x + 29, y + 31], outline=SLOT)
            else:
                paste_icon(img, dr, icons, game, nm, (x, y, x + 29, y + 31))
    return img


def gallery(game, icons, lang="en"):
    """Every artifact that has an icon, with its id and name: to tell icons apart."""
    names = sorted((e["id"], n) for n, e in game.artifacts.items() if icons.has(e["id"]))
    cols = 13
    img = Image.new("RGB", (20 + cols * 132, 20 + ((len(names) + cols - 1) // cols) * 114), BG)
    dr = ImageDraw.Draw(img)
    name_f = font(12)
    for k, (aid, name) in enumerate(names):
        x, y = 20 + (k % cols) * 132, 20 + (k // cols) * 114
        paste_icon(img, dr, icons, game, name, (x, y, x + 60, y + 66))
        for li, line in enumerate(wrap(dr, "%d %s" % (aid, name), name_f, 126, 2)):
            text(dr, x, y + 70 + li * 15, line, name_f, FG, va="top")
    return img


def make(save, what, out_dir, player, heroes=(), icons=None, lang="en"):
    """{kind: path} of the pictures written; kinds without content are left out."""
    os.makedirs(out_dir, exist_ok=True)
    made = {}
    for kind in what:
        if kind == "where":
            img = where_map(save, player, lang)
        elif kind == "parts":
            img = parts_sheet(save, player, icons, lang)
        elif kind == "gear":
            img = gear_sheet(save, list(heroes), icons, lang)
        elif kind == "gallery":
            img = gallery(save.game, icons, lang) if icons else None
        else:
            raise SystemExit("unknown picture %r: where, parts, gear, gallery" % kind)
        if img is None:
            continue
        path = os.path.join(out_dir, kind + ".png")
        img.save(path, optimize=True)
        made[kind] = path
    return made
