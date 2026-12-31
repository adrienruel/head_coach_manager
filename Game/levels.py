"""
Une seule échelle de mots pour tout ce qui n'est pas un attribut visible : moral, cohésion, traits cachés, maîtrise des jeux, usure, confiance... Le joueur lit un niveau, jamais le chiffre.
L'interface a la même échelle (Game/ui/js/core.js, LV).
"""
NAMES = ("Problematic", "Very low", "Low", "Mid", "High", "Very high", "Exceptional")
DEFAULT = (20.0, 35.0, 50.0, 65.0, 80.0, 92.0)


def label(value, edges=DEFAULT) -> str:
    return NAMES[sum(float(value) >= e for e in edges)]


def edges(top, mid, low):
    """Les six seuils d'un trait dont la distribution est connue par trois repères (haut, milieu, bas)."""
    d = (top - low) / 2.0
    return (low - 0.8 * d, low, mid - 0.25 * d, mid + 0.45 * d, top, min(97.0, top + 0.6 * d))
