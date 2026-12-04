"""
Migration des noms d'attributs : elusiveness -> agility (catégorie physique). S'applique aux fichiers CSV / CSV.gz d'un dossier de données
(le jeu courant, les presets, les sauvegardes restaurées) en ne touchant que l'en-tête, et à la ligne d'attribute_cat.csv.
"""
import gzip
import os

RENAMES = {"elusiveness": "agility"}
CATEGORY_FIX = {"agility;technical": "agility;physical"}      # la catégorie change avec le nom : l'agilité est un attribut physique


def _migrate_text(text, is_cat):
    lines = text.split("\n")
    if not lines or not any(old in lines[0] for old in RENAMES) and not is_cat:
        return text
    for old, new in RENAMES.items():
        lines[0] = lines[0].replace(old, new)
    if is_cat:
        for i, line in enumerate(lines):
            for old, new in RENAMES.items():
                line = line.replace(old, new)
            lines[i] = CATEGORY_FIX.get(line.strip(), line) if not line.endswith("\r") else CATEGORY_FIX.get(line.strip(), line.strip()) + "\r"
    return "\n".join(lines)


def migrate_file(path):
    """Retourne True si le fichier a été modifié."""
    gz = path.endswith(".csv.gz")
    if not (gz or path.endswith(".csv")):
        return False
    try:
        with (gzip.open(path, "rb") if gz else open(path, "rb")) as f:
            raw = f.read()
        head = raw.split(b"\n", 1)[0]
        is_cat = os.path.basename(path).startswith("attribute_cat")
        if not is_cat and not any(o.encode() in head for o in RENAMES):
            return False
        text = raw.decode("utf-8")
        new = _migrate_text(text, is_cat)
        if new == text:
            return False
        data = new.encode("utf-8")
        if gz:
            with gzip.open(path, "wb") as f:
                f.write(data)
        else:
            with open(path, "wb") as f:
                f.write(data)
        return True
    except (OSError, UnicodeDecodeError):
        return False


def migrate_tree(root):
    """Parcourt un dossier (récursif) ; retourne le nombre de fichiers migrés."""
    n = 0
    for base, _dirs, files in os.walk(root):
        if "GameLogs" in base or "__pycache__" in base:
            continue
        for name in files:
            n += migrate_file(os.path.join(base, name))
    return n


if __name__ == "__main__":
    import sys
    for r in sys.argv[1:] or ["Players", "Draft", "Rosters", "Teams", "Coaches"]:
        print(r, migrate_tree(r))
