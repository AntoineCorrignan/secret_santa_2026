from config import local_settings


def test_neon_environment_files_preserve_literal_passwords(tmp_path):
    (tmp_path / ".env").write_text("DATABASE_URL=postgresql://example/old\nOTHER=value\n")
    (tmp_path / ".env.local").write_text('DATABASE_URL="postgresql://user:pa${word}@example/new"\n')
    values = local_settings(tmp_path)
    assert values["DATABASE_URL"] == "postgresql://user:pa${word}@example/new"
    assert values["OTHER"] == "value"
