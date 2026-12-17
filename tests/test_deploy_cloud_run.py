"""Réglages Cloud Run du déploiement (`deploy.yml`) dont dépendent le lancement d'Otis et ses données.

- `--cpu-boost` : CPU doublé pendant le démarrage d'une instance, pour raccourcir les démarrages à froid
  (ROADMAP.md, 16/12 ; décision d'Alexis du 17/12). Surcoût : quelques secondes de vCPU par réveil, dans le gratuit.
- `--no-cpu-throttling` : Litestream doit pouvoir répliquer la base entre deux requêtes.
"""
import re
from pathlib import Path

DEPLOY = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "deploy.yml"


def _gcloud_run_deploy_flags() -> list[str]:
    source = DEPLOY.read_text(encoding="utf-8")
    command = re.search(r"gcloud run deploy personal-assistant-hub(.*?)--set-env-vars", source, re.S)
    assert command, "commande `gcloud run deploy personal-assistant-hub` introuvable dans deploy.yml"
    return re.findall(r"--[a-z-]+", command.group(1))


def test_cold_starts_get_the_startup_cpu_boost():
    assert "--cpu-boost" in _gcloud_run_deploy_flags()


def test_cpu_stays_allocated_for_litestream_replication():
    assert "--no-cpu-throttling" in _gcloud_run_deploy_flags()
