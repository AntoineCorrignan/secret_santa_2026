"""Vérifie les parcours complets sur une branche Neon dédiée aux tests."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default=".env.neon-test")
    args = parser.parse_args()
    test = dotenv_values(ROOT / args.env_file, interpolate=False)
    prod = dotenv_values(ROOT / ".env.local", interpolate=False)
    url = test.get("DATABASE_URL", "")
    if not (test.get("NEON_BRANCH") or "").startswith("codex-validation-"):
        raise SystemExit("Refus : le fichier doit désigner une branche codex-validation-* dédiée aux tests.")
    if not url or test.get("NEON_BRANCH_ID") == prod.get("NEON_BRANCH_ID"):
        raise SystemExit("Refus : branche de test absente ou identique à la production.")
    if urlsplit(url).hostname == urlsplit(prod.get("DATABASE_URL", "")).hostname:
        raise SystemExit("Refus : le serveur de test correspond à la production.")
    env = {**os.environ, "TEST_DATABASE_URL": url}
    print("Tests des parcours Streamlit et PostgreSQL sur la branche Neon de validation.", flush=True)
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short"], cwd=ROOT,
                            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    # Aucun secret de connexion ne doit apparaître même en cas d'échec.
    output = result.stdout
    for key in ("DATABASE_URL", "DATABASE_URL_UNPOOLED"):
        if test.get(key):
            output = output.replace(test[key], "[URL_NEON_MASQUÉE]")
    password = urlsplit(url).password
    if password:
        output = output.replace(password, "[MOT_DE_PASSE_MASQUÉ]")
    print(output, end="")
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
