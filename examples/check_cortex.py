"""Check public Cortex source revisions without fetching or changing any files."""

from pathlib import Path
from subprocess import CalledProcessError, check_output

PINS = {
    "CortexIdentity": "77d4025a66722f152bba51a73f8bc9bff34b8938ff284bb0d8da317ba2477458",
    "CortexPolicy": "89d3ced4ce6f5401cbc3621f81dd831d096cb7d428307c27ac59223bf0291513",
    "CortexMemory": "5b7578a393278590152162d1fc00fda02a0a199652b83bd182cb6b1596280c6c",
}


def compatible(path, revision):
    if not (path / ".git").exists():
        return False
    cmd = ["git", "-C", str(path)]
    try:
        head = check_output([*cmd, "rev-parse", "HEAD"], text=True).strip()
        dirty = check_output(
            [
                *cmd,
                "status",
                "--porcelain",
                "--untracked-files=all",
                "--",
                "src",
                "pyproject.toml",
            ]
        )
        return head == revision and not dirty
    except (OSError, CalledProcessError):
        return False


def check(root):
    valid = True
    for name, revision in PINS.items():
        ok = compatible(root / name, revision)
        valid &= ok
        print(
            name, "OK" if ok else f"vérifier les sources et la révision {revision[:12]}"
        )
    return valid


if __name__ == "__main__":
    raise SystemExit(0 if check(Path(__file__).resolve().parents[2]) else 1)
