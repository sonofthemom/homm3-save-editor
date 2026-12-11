"""Heroes III / Horn of the Abyss save files: parsing, analysis, editing.

    from homm3save import Save
    save = Save("AUTOSAVE.GM1")
    save.date, save.towns, save.heroes[0]["name"]
"""
from .format import Save  # noqa: F401
