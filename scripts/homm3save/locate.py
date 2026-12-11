"""Locate save files: the folder of a running game first, then the usual Wine and Proton prefixes."""
import glob
import os
import re
import time

EXE = re.compile(rb"(?i)heroes3|h3hota|hota hd|h3_complete|hotatrailer|hd_launcher")
SAVE = re.compile(r"(?i)\.gm[0-9]$")
MAX_DEPTH = 7


def running_game_dirs():
    """Working folders of running game executables under Wine (Linux /proc only)."""
    out = []
    if not os.path.isdir("/proc"):
        return out
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                cmd = f.read().split(b"\0")[0]
            cwd = os.readlink("/proc/%s/cwd" % pid)
        except OSError:
            continue
        if cmd.lower().endswith(b".exe") and EXE.search(cmd) and "drive_c" in cwd:
            out.append(cwd)
    return sorted(set(out))


def candidate_roots():
    home = os.path.expanduser("~")
    patterns = [
        ".local/share/steamcompat/*/pfx/drive_c", ".local/share/Steam/steamapps/compatdata/*/pfx/drive_c",
        ".steam/steam/steamapps/compatdata/*/pfx/drive_c", ".steam/debian-installation/steamapps/compatdata/*/pfx/drive_c",
        ".wine/drive_c", ".var/app/*/data/wineprefixes/*/drive_c", ".PlayOnLinux/wineprefix/*/drive_c",
        ".config/lutris/runners/wine/*/prefixes/*/drive_c",
    ]
    roots = [os.path.join(home, p) for p in patterns]
    if os.environ.get("WINEPREFIX"):
        roots.append(os.path.join(os.environ["WINEPREFIX"], "drive_c"))
    if os.environ.get("STEAM_COMPAT_DATA_PATH"):
        roots.append(os.path.join(os.environ["STEAM_COMPAT_DATA_PATH"], "pfx", "drive_c"))
    roots += [os.environ[v] for v in ("ProgramFiles", "ProgramFiles(x86)", "USERPROFILE") if os.environ.get(v)]
    return sorted({r for p in roots for r in glob.glob(p) if os.path.isdir(r)})


def find_saves():
    """(running game folders, [(path, mtime, size)] newest first)."""
    found, folders = {}, set()

    def visit(folder, depth, is_game):
        if depth > MAX_DEPTH:
            return
        try:
            entries = list(os.scandir(folder))
        except OSError:
            return
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    if e.name.lower() != "windows":
                        visit(e.path, depth + 1, is_game or e.name.lower() == "games")
                elif SAVE.search(e.name):
                    st = e.stat()
                    found[e.path] = (st.st_mtime, st.st_size)
                    folders.add(e.path.rsplit(os.sep, 1)[0])
            except OSError:
                continue

    for folder in running_game_dirs():
        visit(folder, 0, True)
    for root in candidate_roots():
        visit(root, 0, False)
    saves = sorted(((p, m, s) for p, (m, s) in found.items()), key=lambda x: -x[1])
    return running_game_dirs(), saves, sorted(folders)


def report():
    dirs, saves, folders = find_saves()
    L = []
    if dirs:
        L.append("running game: " + ", ".join(dirs))
    if folders:
        L.append("folders with saves: " + ", ".join(folders))
    if not saves:
        L.append("no saves found (set WINEPREFIX or STEAM_COMPAT_DATA_PATH if the game is elsewhere)")
    L.append("saves (%d, newest first):" % len(saves))
    for p, m, s in saves[:40]:
        L.append("  %s %9d %s%s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(m)), s, p,
                                    "   <== AUTOSAVE" if os.path.basename(p).upper() == "AUTOSAVE.GM1" else ""))
    if len(saves) > 40:
        L.append("  ... %d more" % (len(saves) - 40))
    return "\n".join(L)


def game_dirs():
    """Folders of Heroes 3 / HotA installations, they contain Data/H3ab_bmp.lod: a running game first."""
    found = [d for d in running_game_dirs() if os.path.isfile(os.path.join(d, "Data", "H3ab_bmp.lod"))]
    if found:
        return sorted(set(found))
    for root in candidate_roots():
        for folder, dirs, files in os.walk(root):
            deep = folder[len(root):].count(os.sep) >= 4
            dirs[:] = [] if deep else [d for d in dirs if d.lower() != "windows"]
            if "H3ab_bmp.lod" in files and os.path.basename(folder).lower() == "data":
                found.append(os.path.dirname(folder))
    return sorted(set(found))
