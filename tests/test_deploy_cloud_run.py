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


def test_dev_read_key_secret_reaches_cloud_run_only_when_configured():
    """Clé de lecture développeur (accord d'Alexis le 17/12) : secret GitHub `DEV_READ_API_KEY`, facultatif."""
    source = DEPLOY.read_text(encoding="utf-8")
    assert "DEV_READ_API_KEY: ${{ secrets.DEV_READ_API_KEY }}" in source
    assert 'if [ -n "$DEV_READ_API_KEY" ]; then\n            ENV_VARS="${ENV_VARS},DEV_READ_API_KEY=${DEV_READ_API_KEY}"' in source


def test_deployments_wait_for_each_other():
    """25/12 : deux PR mergées à 18 s d'écart ont déployé en parallèle, l'ancienne version a écrasé la nouvelle.

    La file couvre tout le workflow (niveau racine) : sur le seul job `deploy`, un ancien commit aux tests plus lents
    passerait encore après le nouveau.
    """
    before_jobs = DEPLOY.read_text(encoding="utf-8").split("\njobs:")[0]
    assert "\nconcurrency:\n  group: deploy-prod\n  cancel-in-progress: false\n" in before_jobs
