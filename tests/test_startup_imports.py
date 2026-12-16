"""Lancement à froid : l'import de l'application ne charge pas les modules lourds dont elle n'a pas besoin tout de suite.

Mesure du 16/12 (ROADMAP.md) : le SDK `anthropic` pesait 0,8 s sur 1,45 s d'import de `app.main`, alors qu'il ne
sert qu'à l'expert Claude, appelé rarement. Un sous-processus neuf est nécessaire : les autres tests l'ont déjà importé.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LAZY_MODULES = ("anthropic",)


def _modules_loaded_by_app_import() -> set[str]:
    code = "import json, sys; import app.main; print(json.dumps(sorted(sys.modules)))"
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    return set(json.loads(result.stdout.strip().splitlines()[-1]))


def test_app_import_does_not_load_heavy_sdks():
    loaded = _modules_loaded_by_app_import()
    assert [name for name in LAZY_MODULES if name in loaded] == []
