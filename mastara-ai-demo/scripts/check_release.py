"""Contrôle avant publication : secrets, données personnelles, chemins privés, taille.

    python scripts/check_release.py
Examine les fichiers que Git publierait. Code de sortie 1 si un problème est trouvé.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = {
    "clé ou jeton": r"AIza[\w-]{30,}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_\w{30,}|github_pat_\w{20,}|hf_\w{30,}"
                    r"|AKIA[0-9A-Z]{16}|xox[abp]-|-----BEGIN [A-Z ]*PRIVATE KEY|eyJ[\w-]{20,}\.eyJ",
    "mot de passe écrit": r"(?i)(?:password|passwd|secret|api_?key|token)\s*[=:]\s*[\"'][^\"'\s]{8,}[\"']",
    "adresse électronique": r"[\w.+-]+@(?!exemple|example)[\w-]+\.(?:com|ma|fr|org|net)\b",
    "chemin privé": r"(?i)\b[A-Z]:[\\/]+Users[\\/]|/home/\w+/|/c/Users/|OneDrive|MASTARA-AI-LLM",
    "téléphone marocain": r"(?<!\d)(?:\+212|0)[ .]?[5-7](?:[ .-]?\d{2}){4}(?!\d)",
}
FORBIDDEN = re.compile(r"(^|/)(\.env|secrets\.toml|.*\.(pem|key|pfx|log|zip)|\.venv/.*|__pycache__/.*)$")


def tracked() -> list[str]:
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    output = subprocess.run(command, cwd=ROOT, capture_output=True, check=True).stdout
    return sorted(p for p in output.decode("utf-8").split("\0") if p and (ROOT / p).is_file())


def main() -> int:
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8").stdout.strip()
    problems, total = [], 0
    if not top or Path(top).resolve() != ROOT:
        problems.append(f"La racine Git n'est pas ce dossier : {top or 'aucune'}")
    files = tracked() if not problems else []
    for name in files:
        path = ROOT / name
        size = path.stat().st_size
        total += size
        if FORBIDDEN.search(name):
            problems.append(f"{name} : ne doit pas être publié")
        if size > 20 * 2**20:
            problems.append(f"{name} : {size / 2**20:.0f} Mo")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_bytes().decode("latin-1")  # PDF et images : métadonnées lisibles
            if path.suffix in (".ttf", ".traineddata"):
                continue
        if path.resolve() == Path(__file__).resolve():
            continue
        for label, pattern in RULES.items():
            if path.suffix == ".svg" and label.startswith("téléphone"):
                continue  # coordonnées de dessin
            for match in re.finditer(pattern, text):
                problems.append(f"{name} : {label} : {match.group()[:12]}...")
    print(f"{len(files)} fichiers, {total / 2**20:.1f} Mo")
    print("\n".join(problems) or "Aucun secret, chemin privé ni coordonnée trouvé.")
    return bool(problems)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
