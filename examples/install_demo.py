"""Install the public simulation without modifying neighbouring checkouts."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from check_cortex import PINS, compatible

ROOT = Path(__file__).resolve().parents[1]


def run(*cmd, offline=True):
    subprocess.run(cmd, check=True, cwd=ROOT, env=environment(offline))


def environment(offline=True):
    # Keep credentials and personal configuration out of child processes.
    env = {
        k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ
    }
    env.update(
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        NPM_CONFIG_USERCONFIG=os.devnull,
        UV_NO_CONFIG="1",
        UV_OFFLINE="1" if offline else "0",
        npm_config_offline="true" if offline else "false",
    )
    return env


def sources(offline):
    result = []
    for name, revision in PINS.items():
        local = ROOT.parent / name
        cached = ROOT / ".demo-deps" / name
        source = next((p for p in (cached, local) if compatible(p, revision)), None)
        if source is None:
            if offline or cached.exists():
                raise SystemExit(
                    f"{name} absent ou incompatible. Révision requise {revision[:12]}. Aucun dépôt remplacé."
                )
            cached.parent.mkdir(exist_ok=True)
            with TemporaryDirectory(dir=cached.parent) as tmp:
                stage = Path(tmp) / name
                run(
                    "git",
                    "clone",
                    "--no-checkout",
                    f"https://github.com/tmcuh1982/{name}.git",
                    stage,
                    offline=False,
                )
                run("git", "-C", stage, "switch", "--detach", revision)
                if not compatible(stage, revision):
                    raise SystemExit(f"Révision invalide pour {name}")
                stage.rename(cached)
            source = cached
        print(name, revision[:12], flush=True)
        result.append(source)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Utiliser uniquement les sources et caches locaux",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Tester sans installation ni téléchargement",
    )
    parser.add_argument(
        "--init-mux",
        type=Path,
        metavar="FICHIER",
        help="Créer uniquement un modèle de configuration CortexMux hors du dépôt",
    )
    args = parser.parse_args()
    if args.init_mux:
        target = args.init_mux.expanduser().resolve()
        if target == ROOT or ROOT in target.parents or target.exists():
            raise SystemExit(
                "Choisir un nouveau fichier hors du dépôt. Aucun fichier remplacé."
            )
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        template = (ROOT / "examples/cortexmux.example.toml").read_bytes()
        with os.fdopen(
            os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
        ) as stream:
            stream.write(template)
        print(
            "Modèle créé hors dépôt. Compléter les champs puis utiliser --mux-config au lancement."
        )
        return
    offline = args.offline or args.check
    tools = ("git",) if args.check else ("git", "uv", "node", "npm")
    missing = [tool for tool in tools if not shutil.which(tool)]
    if missing:
        raise SystemExit("Prérequis manquants – " + ", ".join(missing))
    print("1/3 · Vérification des projets Cortex", flush=True)
    deps = sources(offline)
    env = ROOT / ".venv-web"
    python = env / "bin/python"
    if env.is_symlink() or (env.exists() and not (env / "pyvenv.cfg").is_file()):
        raise SystemExit(
            "Environnement .venv-web non reconnu. Installation interrompue."
        )
    print("2/3 · Environnement Python et interface Web", flush=True)
    if not args.check and not env.exists():
        run("uv", "venv", "--python", "3.12", env, offline=offline)
    if not python.is_file():
        raise SystemExit("Lancer Installer-Demo.command pour préparer Python 3.12.")
    run(
        python,
        "-I",
        "-c",
        "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 'Python 3.12 requis')",
    )
    if not args.check:
        run(
            "uv",
            "pip",
            "install",
            "--no-sources",
            "--python",
            python,
            ".",
            *deps,
            "-r",
            "examples/requirements-web.txt",
            "-c",
            "examples/constraints-web.txt",
            offline=offline,
        )
        run(
            "npm",
            "ci",
            "--prefix",
            "examples/public_web",
            "--ignore-scripts",
            "--no-audit",
            "--no-fund",
            offline=offline,
        )
    print("3/3 · Vérifications hors ligne", flush=True)
    run(python, "-E", "-s", "examples/check_public_demo.py")
    run(python, "-E", "-s", "examples/check_mux.py")
    print("Démo prête. Lancer ./Jarvis-Demo.command puis ouvrir http://127.0.0.1:8797/")


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, OSError):
        sys.exit(
            "Installation interrompue. Vérifier les prérequis, les caches et les versions."
        )
