"""« Approfondis » : seule porte d'entrée vers l'expert Claude, reconnue sans LLM (décision d'Alexis du 18/12/2026).

Claude est payant : il ne répond que si l'utilisateur le demande, par cette phrase ou par le lien « Approfondir » de la
PWA, jamais à l'initiative de Gemini. La demande commence par le verbe (« approfondis », « tu peux approfondir ? »,
« approfondis la question du genou ») ; fautes de frappe tolérées (« appronfondie »). « Note : approfondir… » n'en est
pas une.
"""
import re

_DEEPEN = re.compile(
    r"^(?:otis\s*,?\s*)?(?:(?:est-ce\s+que\s+)?tu\s+(?:peux|pourrais)\s+)?app?ro?n?fondi\w*\b",
    re.IGNORECASE,
)


def is_deepen_request(query: str) -> bool:
    return bool(_DEEPEN.match(query.strip()))
