"""Tests unitaires et structurels pour la conteneurisation Docker et le déploiement Cloud."""

from pathlib import Path
import re

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_dockerfile_configuration():
    """Valide les bonnes pratiques de conteneurisation pour le Cloud."""
    dockerfile_path = ROOT_DIR / "Dockerfile"
    assert dockerfile_path.exists(), "Le fichier Dockerfile doit exister à la racine du projet."

    content = dockerfile_path.read_text(encoding="utf-8")

    # Image de base Python 3.12 slim
    assert "python:3.12" in content
    assert "slim" in content

    # Bonnes pratiques environnement
    assert "PYTHONUNBUFFERED=1" in content
    # Prise en charge dynamique de la variable $PORT pour Cloud Run / PaaS
    assert "PORT" in content
    entrypoint_script = ROOT_DIR / "scripts" / "entrypoint.sh"
    combined_content = content + "\n" + (entrypoint_script.read_text(encoding="utf-8") if entrypoint_script.exists() else "")
    assert "uvicorn app.main:app" in combined_content
    assert "0.0.0.0" in combined_content


def test_dockerfile_sets_paris_timezone():
    """Le conteneur doit vivre à l'heure de Paris : sinon « aujourd'hui » = la veille entre 00h et 02h."""
    content = (ROOT_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "TZ=Europe/Paris" in content


def test_deploy_workflow_forwards_nlu_mode():
    """`--set-env-vars` remplace toutes les variables : NLU_MODE doit venir du pipeline, pas de la console."""
    content = (ROOT_DIR / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "NLU_MODE: ${{ vars.NLU_MODE }}" in content
    assert "NLU_MODE=${NLU_MODE}" in content


def test_deploy_workflow_forwards_the_anthropic_key_from_a_secret():
    """Expert Claude (Phase 6.10) : la clé vient d'un secret GitHub, jamais du dépôt ; absente = Gemini seul."""
    content = (ROOT_DIR / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}" in content
    assert "ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}" in content


def test_dockerignore_security_exclusions():
    """Valide que les fichiers sensibles et temporaires sont exclus de l'image Docker."""
    dockerignore_path = ROOT_DIR / ".dockerignore"
    assert dockerignore_path.exists(), "Le fichier .dockerignore doit exister."

    content = dockerignore_path.read_text(encoding="utf-8")
    lines = [line.strip() for line in content.splitlines() if line.strip() and not line.startswith("#")]

    # Fichiers sensibles
    assert ".env" in lines
    assert "credentials.json" in lines

    # Fichiers environnement & caches
    assert ".venv" in lines
    assert "__pycache__" in lines or "**/__pycache__" in lines
    assert ".git" in lines


def test_litestream_configuration_in_dockerfile():
    """Valide l'intégration de Litestream pour la persistance SQLite en Cloud."""
    dockerfile_path = ROOT_DIR / "Dockerfile"
    assert dockerfile_path.exists()
    content = dockerfile_path.read_text(encoding="utf-8")

    # Présence du binaire officiel Litestream
    assert "litestream" in content
    # Présence du script entrypoint exécutable
    assert "entrypoint.sh" in content


def test_litestream_entrypoint_script():
    """Valide la structure et la logique du script d'entrée du conteneur (scripts/entrypoint.sh)."""
    entrypoint_path = ROOT_DIR / "scripts" / "entrypoint.sh"
    assert entrypoint_path.exists(), "Le script scripts/entrypoint.sh doit exister."

    content = entrypoint_path.read_text(encoding="utf-8")

    # Présence du shebang shell
    assert content.startswith("#!/bin/sh") or content.startswith("#!/bin/bash")
    # Gestion du repli si aucune URL de réplication n'est fournie
    assert "LITESTREAM_REPLICA_URL" in content
    assert "uvicorn app.main:app" in content
    # Commandes de restauration et réplication Litestream
    assert "litestream restore" in content
    assert "litestream replicate" in content


def test_deploy_workflow_litestream_support():
    """Valide que le workflow de déploiement prend en charge la réplication Litestream."""
    workflow_path = ROOT_DIR / ".github" / "workflows" / "deploy.yml"
    assert workflow_path.exists()
    content = workflow_path.read_text(encoding="utf-8")

    assert "LITESTREAM_REPLICA_URL" in content


def test_demo_eval_workflow_is_manual_and_only_gets_the_gemini_key():
    """Évaluation de la démo contre le vrai LLM : lancement manuel seul, aucun secret donnant accès aux vraies données."""
    content = (ROOT_DIR / ".github" / "workflows" / "eval-demo.yml").read_text(encoding="utf-8")
    triggers = content.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    assert "workflow_dispatch:" in triggers
    assert not any(t in triggers for t in ("push:", "pull_request:", "schedule:"))
    assert set(re.findall(r"secrets\.(\w+)", content)) == {"GEMINI_API_KEY"}
    assert "scripts/eval_demo_scenarios.py" in content
