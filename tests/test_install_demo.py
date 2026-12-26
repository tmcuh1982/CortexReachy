"""Public installer tests. No network or dependency installation."""

import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def installer(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "examples"))
    import install_demo

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setattr(install_demo, "ROOT", project)
    monkeypatch.setattr(install_demo, "PINS", {"CortexDemo": "a" * 40})
    return install_demo


def test_missing_offline(installer, monkeypatch):
    monkeypatch.setattr(installer, "run", lambda *a: pytest.fail("unexpected download"))
    with pytest.raises(SystemExit):
        installer.sources(True)


def test_pinned_local_checkout(installer, monkeypatch):
    repo = installer.ROOT.parent / "CortexDemo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], text=True
        ).strip()

    git("init", "-q")
    source = repo / "pyproject.toml"
    source.write_text("# fixture")
    git("add", "pyproject.toml")
    git(
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=demo@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
        "commit",
        "-qm",
        "fixture",
    )
    installer.PINS["CortexDemo"] = git("rev-parse", "HEAD")
    assert installer.sources(True) == [repo]
    source.write_text("# local edit")
    with pytest.raises(SystemExit):
        installer.sources(True)
    assert source.read_text() == "# local edit"


def test_no_credentials(installer, monkeypatch):
    for key in ("CORTEXMUX_SERVER_TOKEN", "GITHUB_TOKEN", "NPM_TOKEN", "UV_INDEX_URL"):
        monkeypatch.setenv(key, "fake")
        assert key not in installer.environment()
