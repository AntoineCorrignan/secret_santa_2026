"""Variables locales Neon, sans écraser l'environnement ou les secrets Cloud."""
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent


def local_settings(root=ROOT):
    return {
        **dotenv_values(root / ".env", interpolate=False),
        **dotenv_values(root / ".env.local", interpolate=False),
    }
