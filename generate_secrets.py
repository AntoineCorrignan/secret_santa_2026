"""Génère les secrets à copier dans Streamlit, sans mot de passe en clair."""
import getpass
import secrets

from security import hash_password

if __name__ == "__main__":
    password = getpass.getpass("Mot de passe admin (16 caractères minimum) : ")
    if not 16 <= len(password) <= 256:
        raise SystemExit("Choisir entre 16 et 256 caractères.")
    if password != getpass.getpass("Confirmer : "):
        raise SystemExit("Les mots de passe ne correspondent pas.")
    print(f'ADMIN_PASSWORD_HASH = "{hash_password(password)}"')
    print(f'TOKEN_SECRET = "{secrets.token_urlsafe(48)}"')
