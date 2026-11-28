"""Hachage des mots de passe et liens personnels signés."""
import hashlib
import hmac
import secrets


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000)
    return f"pbkdf2_sha256$600000${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256" or int(iterations) != 600_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations))
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def make_token(participant_id: str, version: int, secret: str) -> str:
    payload = f"{participant_id}.{version}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def read_token(token: str, secret: str) -> tuple[str, int]:
    try:
        if len(token) > 200:
            raise ValueError
        participant_id, version_text, _ = token.split(".")
        version = int(version_text)
        if not hmac.compare_digest(token, make_token(participant_id, version, secret)):
            raise ValueError
        return participant_id, version
    except (ValueError, TypeError):
        raise ValueError("Ce lien personnel est invalide ou a été révoqué.") from None
