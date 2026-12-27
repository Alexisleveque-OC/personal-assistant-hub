"""Recherche d'un mot dans les remarques d'une séance, pour les trophées. Fonction pure.

Mot entier seulement (« souvent » n'est pas « vent ») et non nié (« pas de vent », « sans pluie »).
"""
import re
from functools import lru_cache
from typing import Iterable, Optional, Tuple

_NEGATION = r"(?:pas|sans|aucune?|ni|zéro)\s+(?:eu\s+)?(?:d['’]\s*|(?:de|du|la|le)\s+)?"


@lru_cache(maxsize=None)
def _pattern(words: Tuple[str, ...]) -> re.Pattern:
    forms = "|".join(re.escape(w[:-1]) + r"\w*" if w.endswith("*") else re.escape(w) + "[sx]?" for w in words)
    return re.compile(rf"(?<!\w)(?P<negation>{_NEGATION})?(?:{forms})(?!\w)", re.IGNORECASE)


@lru_cache(maxsize=50_000)  # l'historique est rejoué séance par séance : mêmes remarques relues des centaines de fois
def _mentions(remarks: str, words: Tuple[str, ...], negated_too: bool) -> bool:
    return any(negated_too or not found["negation"] for found in _pattern(words).finditer(remarks))


def mentions(remarks: Optional[str], words: Iterable[str], negated_too: bool = False) -> bool:
    """Vrai si la remarque contient un des mots (pluriel accepté ; `rigol*` = tout mot commençant ainsi)."""
    return bool(remarks) and _mentions(remarks, tuple(words), negated_too)
