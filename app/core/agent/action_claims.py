"""Contrôle de la réponse de Gemini : une action annoncée (« c'est noté », « j'ai ajouté… ») doit avoir eu lieu.

Journal de prod : Gemini recopie parfois la phrase de confirmation du tour précédent sans appeler aucun outil.
Le contrôle ne compare pas le détail de la phrase, seulement l'annonce et l'existence d'une modification réussie.
"""
import re

READ_TOOL_PREFIXES = ("get_", "find_", "list_")
_OTHER_READ_TOOLS = frozenset({"demander_expert"})

CORRECTION = (
    "[Contrôle automatique de l'application, pas un message de l'utilisateur] Ta réponse annonce une action, mais "
    "aucune modification n'a réussi pendant ce tour. Si l'utilisateur demande cette action, appelle l'outil maintenant. "
    "Sinon, reformule ta réponse sans rien annoncer de fait ; pour une action d'un échange précédent, dis « tout à "
    "l'heure ». Ne parle pas de ce contrôle."
)
NOTHING_DONE = "Attention, vérification faite : je n'ai rien modifié. Redis-moi ta demande si tu voulais un changement."

_DONE = (
    r"(?:ajout|not|enregistr|planifi|programm|modifi|chang|corrig|remplac|supprim|enlev|annul|coch|cré|déplac"
    r"|pré-?déclar)ée?s?|retirée?s?|mis(?:es?)?|prévue?s?"
)
_ADVERBS = r"(?:(?:bien|aussi|également|donc|maintenant|désormais) )*"
_CLAIM = re.compile(
    rf"\b(?:j'ai|je (?:l'|les |t'|te l'|te les |vous )ai) {_ADVERBS}(?:{_DONE})\b"
    rf"|\bc'est {_ADVERBS}(?:fait|ajouté|noté|enregistré|planifié|programmé|modifié|mis à jour|changé|corrigé|remplacé"
    r"|retiré|supprimé|enlevé|annulé|coché|créé)\b"
    rf"|(?<!n')\b(?:est|sont|a été|ont été) {_ADVERBS}(?:(?:ajout|modifi|remplac|supprim|annul)ée?s?|retirée?s?|mise?s? à jour)\b",
    re.IGNORECASE,
)
# Action d'un échange précédent, ou accusé de réception qui dit lui-même que rien n'est fait.
_NOT_NOW = re.compile(r"\bdéjà\b|tout à l'heure|plus tôt|précédemment|\bcomme je\b|je n'ai rien", re.IGNORECASE)
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]*")


def is_write_tool(name: str) -> bool:
    return not name.startswith(READ_TOOL_PREFIXES) and name not in _OTHER_READ_TOOLS


def claims_action(text: str) -> bool:
    """La réponse affirme-t-elle qu'une modification vient d'être faite ? Les questions n'affirment rien."""
    return any(
        _CLAIM.search(sentence) and not _NOT_NOW.search(sentence)
        for sentence in _SENTENCE.findall(text.replace("’", "'"))
        if not sentence.rstrip().endswith("?")
    )
