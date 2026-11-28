"""Une édition, un tirage transactionnel, accès participant limité au lien signé."""
from contextlib import contextmanager
from datetime import datetime, timezone
import secrets
import uuid

from sqlalchemy import (Boolean, CheckConstraint, Column, Float, ForeignKey, Integer,
                        MetaData, String, Table, Text, create_engine, insert, select, update, delete)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from security import make_token, read_token

metadata = MetaData()
edition = Table("edition", metadata,
    Column("id", Integer, primary_key=True),
    Column("drawn", Boolean, nullable=False, default=False),
    Column("drawn_at", String(40)),
    Column("login_failures", Integer, nullable=False, default=0),
    Column("login_window", Float, nullable=False, default=0),
    CheckConstraint("id = 1"))
participants = Table("participants", metadata,
    Column("id", String(32), primary_key=True),
    Column("name", String(100), nullable=False),
    Column("name_key", String(200), nullable=False, unique=True),
    Column("wishlist", Text, nullable=False, default=""),
    Column("token_version", Integer, nullable=False, default=1))
assignments = Table("assignments", metadata,
    Column("giver_id", String(32), ForeignKey("participants.id"), primary_key=True),
    Column("recipient_id", String(32), ForeignKey("participants.id"), nullable=False, unique=True),
    CheckConstraint("giver_id <> recipient_id"))


class Store:
    @staticmethod
    def _engine(url):
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        options = {"connect_args": {"prepare_threshold": None, "connect_timeout": 10}} if url.startswith("postgresql") else {}
        return create_engine(url, pool_pre_ping=True, **options)

    def __init__(self, url: str, secret: str, schema_url: str = ""):
        self.secret = secret
        self.engine = self._engine(url)
        schema_engine = self._engine(schema_url) if schema_url else self.engine
        try:
            metadata.create_all(schema_engine)
        finally:
            if schema_engine is not self.engine:
                schema_engine.dispose()
        with self.engine.begin() as conn:
            dialect_insert = pg_insert if self.engine.dialect.name == "postgresql" else sqlite_insert
            conn.execute(dialect_insert(edition).values(id=1, drawn=False, login_failures=0, login_window=0).on_conflict_do_nothing())

    @contextmanager
    def locked(self):
        with self.engine.connect() as conn:
            if self.engine.dialect.name == "sqlite":
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            else:
                conn.begin()
            try:
                state = conn.execute(select(edition).where(edition.c.id == 1).with_for_update()).mappings().one()
                yield conn, state
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def status(self):
        with self.engine.connect() as conn:
            return dict(conn.execute(select(edition)).mappings().one())

    def roster(self):
        with self.engine.connect() as conn:
            rows = conn.execute(select(participants).order_by(participants.c.name_key)).mappings()
            return [{"id": r["id"], "name": r["name"], "has_wishes": bool(r["wishlist"].strip()),
                     "token": make_token(r["id"], r["token_version"], self.secret)} for r in rows]

    def add(self, name: str):
        name = " ".join(name.split())
        if not 1 <= len(name) <= 100:
            raise ValueError("Indiquer un nom de 1 à 100 caractères.")
        with self.locked() as (conn, state):
            if state["drawn"]:
                raise ValueError("Les participants sont figés après le tirage.")
            if conn.execute(select(participants.c.id).where(participants.c.name_key == name.casefold())).first():
                raise ValueError("Ce nom existe déjà. Ajouter un nom de famille pour distinguer les homonymes.")
            conn.execute(insert(participants).values(id=uuid.uuid4().hex, name=name, name_key=name.casefold(), wishlist="", token_version=1))

    def remove(self, participant_id: str):
        with self.locked() as (conn, state):
            if state["drawn"]:
                raise ValueError("Les participants sont figés après le tirage.")
            conn.execute(delete(participants).where(participants.c.id == participant_id))

    def rotate(self, participant_id: str):
        with self.locked() as (conn, _):
            conn.execute(update(participants).where(participants.c.id == participant_id).values(token_version=participants.c.token_version + 1))

    def draw(self):
        with self.locked() as (conn, state):
            if state["drawn"]:
                raise ValueError("Le tirage a déjà été effectué.")
            ids = list(conn.execute(select(participants.c.id)).scalars())
            if len(ids) < 3:
                raise ValueError("Ajouter au moins 3 participants pour garder un peu de mystère.")
            # Rejet d'une permutation uniforme : uniforme parmi tous les dérangements.
            recipients = ids.copy()
            rng = secrets.SystemRandom()
            while True:
                rng.shuffle(recipients)
                if all(a != b for a, b in zip(ids, recipients)):
                    break
            conn.execute(insert(assignments), [{"giver_id": a, "recipient_id": b} for a, b in zip(ids, recipients)])
            conn.execute(update(edition).where(edition.c.id == 1).values(drawn=True, drawn_at=datetime.now(timezone.utc).isoformat()))

    def _identity(self, conn, token):
        pid, version = read_token(token, self.secret)
        person = conn.execute(select(participants).where(participants.c.id == pid, participants.c.token_version == version)).mappings().first()
        if person is None:
            raise ValueError("Ce lien personnel est invalide ou a été révoqué.")
        return person

    def personal(self, token: str):
        with self.engine.connect() as conn:
            person = self._identity(conn, token)
            recipient = conn.execute(select(participants.c.name, participants.c.wishlist).join(
                assignments, assignments.c.recipient_id == participants.c.id).where(assignments.c.giver_id == person["id"])).mappings().first()
            return {"name": person["name"], "wishlist": person["wishlist"], "recipient": dict(recipient) if recipient else None}

    def save_wishes(self, token: str, wishes: str):
        if len(wishes) > 5000:
            raise ValueError("La liste est limitée à 5 000 caractères.")
        with self.locked() as (conn, _):
            person = self._identity(conn, token)
            conn.execute(update(participants).where(participants.c.id == person["id"]).values(wishlist=wishes.strip()))

    def login(self, password: str, password_hash: str, now: float) -> bool:
        from security import verify_password
        # Limite globale persistée : ne se contourne pas en ouvrant une nouvelle session.
        with self.locked() as (conn, state):
            failures = state["login_failures"] if now - state["login_window"] < 60 else 0
            start = state["login_window"] if failures else now
            if failures >= 10:
                return False
            ok = verify_password(password, password_hash)
            conn.execute(update(edition).where(edition.c.id == 1).values(
                login_failures=0 if ok else failures + 1, login_window=start))
            return ok
