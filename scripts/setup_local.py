"""Configure Streamlit à partir de Neon sans afficher les secrets."""
import json
from pathlib import Path
import secrets
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import local_settings
from security import hash_password


def main():
    env = local_settings()
    if not env.get("DATABASE_URL"):
        raise SystemExit("Exécuter neon deploy pour récupérer DATABASE_URL.")
    directory = ROOT / ".streamlit"
    directory.mkdir(exist_ok=True)
    target = directory / "secrets.toml"
    existing = tomllib.loads(target.read_text()) if target.exists() else {}
    additions = {}
    for key, value in {
        "DATABASE_URL": env["DATABASE_URL"],
        "DATABASE_URL_UNPOOLED": env.get("DATABASE_URL_UNPOOLED", ""),
        "APP_BASE_URL": "http://localhost:8501/",
        "TOKEN_SECRET": secrets.token_urlsafe(48),
    }.items():
        if value and not existing.get(key):
            additions[key] = value
    if not existing.get("ADMIN_PASSWORD_HASH"):
        password = secrets.token_urlsafe(24)
        password_file = directory / "admin-password.txt"
        # Éviter d'écraser un mot de passe qui existerait déjà.
        with password_file.open("x") as handle:
            password_file.chmod(0o600)
            handle.write(password + "\n")
        additions["ADMIN_PASSWORD_HASH"] = hash_password(password)
        print("Mot de passe admin créé dans .streamlit/admin-password.txt (privé).")
    with target.open("a") as handle:
        target.chmod(0o600)
        for key, value in additions.items():
            handle.write(f"\n{key} = {json.dumps(value)}\n")
    print("Configuration Streamlit prête : .streamlit/secrets.toml (privé).")


if __name__ == "__main__":
    main()
