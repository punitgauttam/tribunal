"""Deployment config checks (spec §8, AGENTS.md fixed point 6)."""

import re
import subprocess

import yaml

from tribunal import PROJECT_ROOT


def test_render_blueprint():
    data = yaml.safe_load((PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8"))
    (svc,) = data["services"]
    assert svc["type"] == "web" and svc["runtime"] == "python" and svc["plan"] == "free"
    assert svc["buildCommand"] == "pip install -r requirements.txt"
    assert "uvicorn tribunal.web.app:app" in svc["startCommand"] and "$PORT" in svc["startCommand"]
    assert "--app-dir src" in svc["startCommand"]
    key = [e for e in svc["envVars"] if e["key"] == "OPENROUTER_API_KEY"]
    assert key == [{"key": "OPENROUTER_API_KEY", "sync": False}]  # no value in the repo


def test_requirements_pinned():
    for line in (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            assert "==" in line, line


def test_no_secrets_or_agent_files_tracked():
    try:
        files = subprocess.run(["git", "ls-files"], cwd=PROJECT_ROOT, capture_output=True, text=True,
                               check=True).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        return  # not a git checkout (e.g. a deploy bundle)
    bad = [f for f in files if f == ".env" or f.endswith("/.env") or f == "CLAUDE.md" or f.startswith(".claude/")]
    assert bad == []
    for f in files:
        path = PROJECT_ROOT / f
        if path.is_file() and path.suffix in {".py", ".md", ".yaml", ".yml", ".json", ".txt", ".html", ".js"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert not re.search(r"sk-or-v1-[0-9a-f]{32,}", text), f  # shape of a real OpenRouter key
