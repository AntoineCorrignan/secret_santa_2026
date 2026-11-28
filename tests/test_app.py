from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import time

import pytest
from sqlalchemy import select
from streamlit.testing.v1 import AppTest

from database import Store, assignments, metadata
from security import hash_password, verify_password

SECRET = "test-only-" * 6
PASSWORD = "test password long enough"
PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(autouse=True)
def isolate_configuration(monkeypatch):
    for key in ("DATABASE_URL", "DATABASE_URL_UNPOOLED", "TOKEN_SECRET", "ADMIN_PASSWORD_HASH", "APP_BASE_URL"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(params=["sqlite"] + (["postgres"] if os.environ.get("TEST_DATABASE_URL") else []))
def store(request, tmp_path):
    url = os.environ["TEST_DATABASE_URL"] if request.param == "postgres" else f"sqlite:///{tmp_path}/test.db"
    result = Store(url, SECRET)
    if request.param == "postgres":
        metadata.drop_all(result.engine)
        result.engine.dispose()
        result = Store(url, SECRET)
    yield result
    if request.param == "postgres":
        metadata.drop_all(result.engine)
    result.engine.dispose()


def populate(store, count=6):
    for n in range(count):
        store.add(f"Personne {n}")
    return store.roster()


def test_draw_is_bijection_without_self_and_persists(store):
    people = populate(store)
    store.draw()
    with store.engine.connect() as conn:
        pairs = list(conn.execute(select(assignments)))
    assert len(pairs) == len(people)
    assert {p.giver_id for p in pairs} == {p.recipient_id for p in pairs}
    assert all(p.giver_id != p.recipient_id for p in pairs)
    reopened = Store(store.engine.url.render_as_string(hide_password=False), SECRET)
    assert reopened.status()["drawn"]
    assert reopened.personal(people[0]["token"])["recipient"]
    reopened.engine.dispose()
    with pytest.raises(ValueError, match="déjà"):
        store.draw()
    with pytest.raises(ValueError, match="figés"):
        store.add("Autre")
    with pytest.raises(ValueError, match="figés"):
        store.remove(people[0]["id"])


def test_personal_wishes_and_recipient_visibility(store):
    people = populate(store)
    for p in people:
        store.save_wishes(p["token"], "Souhaits de " + p["name"])
    assert store.personal(people[0]["token"])["recipient"] is None
    store.draw()
    for p in people:
        data = store.personal(p["token"])
        assert set(data) == {"name", "wishlist", "recipient"}
        assert data["wishlist"] == "Souhaits de " + p["name"]
        assert data["recipient"]["name"] != p["name"]
        assert data["recipient"]["wishlist"] == "Souhaits de " + data["recipient"]["name"]
    with pytest.raises(ValueError):
        store.save_wishes(people[0]["token"], "x" * 5001)


def test_revocation_tampering_and_deleted_participant(store):
    p = populate(store, 1)[0]
    token = p["token"]
    for bad in ("", token + "x", token.replace(".1.", ".2."), "a.b.c", "a" * 300):
        with pytest.raises(ValueError):
            store.personal(bad)
        with pytest.raises(ValueError):
            store.save_wishes(bad, "attaque")
    store.save_wishes(token, "Un livre")
    store.rotate(p["id"])
    with pytest.raises(ValueError):
        store.personal(token)
    with pytest.raises(ValueError):
        store.save_wishes(token, "attaque")
    new_token = store.roster()[0]["token"]
    assert store.personal(new_token)["wishlist"] == "Un livre"
    store.remove(p["id"])
    with pytest.raises(ValueError):
        store.personal(new_token)


def test_validation_and_insufficient_participants(store):
    for bad in ("  ", "x" * 101):
        with pytest.raises(ValueError):
            store.add(bad)
    store.add("  Camille  Dupont ")
    with pytest.raises(ValueError, match="existe"):
        store.add("camille dupont")
    with pytest.raises(ValueError, match="3 participants"):
        store.draw()
    assert not store.status()["drawn"]


def test_concurrent_draw_is_only_committed_once(store):
    populate(store, 12)
    def draw():
        try:
            store.draw()
            return "ok"
        except ValueError:
            return "already"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: draw(), range(2))) == ["already", "ok"]
    with store.engine.connect() as conn:
        assert len(conn.execute(select(assignments)).all()) == 12


def test_password_and_shared_rate_limit(store):
    assert verify_password(PASSWORD, PASSWORD_HASH)
    assert not verify_password("wrong", PASSWORD_HASH)
    assert not verify_password(PASSWORD, "invalid")
    for _ in range(10):
        assert not store.login("wrong", PASSWORD_HASH, 1000)
    assert not store.login(PASSWORD, PASSWORD_HASH, 1001)
    assert store.login(PASSWORD, PASSWORD_HASH, 1061)


def app(store):
    test = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
    test.secrets.update({"DATABASE_URL": store.engine.url.render_as_string(hide_password=False),
                         "DATABASE_URL_UNPOOLED": store.engine.url.render_as_string(hide_password=False),
                         "TOKEN_SECRET": SECRET, "ADMIN_PASSWORD_HASH": PASSWORD_HASH,
                         "APP_BASE_URL": "http://localhost:8501/"})
    return test


def button(test, label):
    return next(b for b in test.button if b.label == label)


def test_streamlit_admin_gate_and_login(store):
    populate(store, 3)
    test = app(store)
    test.query_params["page"] = "admin"
    test.run()
    assert not test.exception
    assert not test.metric
    assert not test.code
    test.text_input[0].set_value("wrong")
    button(test, "Entrer dans l’atelier").click().run()
    assert test.error
    assert not test.metric
    test.text_input[0].set_value(PASSWORD)
    button(test, "Entrer dans l’atelier").click().run()
    assert not test.exception
    assert len(test.code) == 3
    test.checkbox[0].check().run()
    button(test, "🎲 Lancer le tirage").click().run()
    assert not test.exception
    assert store.status()["drawn"]
    button(test, "Se déconnecter").click().run()
    assert not test.metric
    assert not test.code


def test_streamlit_participant_save_and_reveal(store):
    p = populate(store, 3)[0]
    test = app(store)
    test.query_params["token"] = p["token"]
    test.run()
    assert not test.exception
    assert not test.code
    test.text_area[0].set_value("Un livre et du chocolat")
    button(test, "Enregistrer ma liste").click().run()
    assert store.personal(p["token"])["wishlist"] == "Un livre et du chocolat"
    store.draw()
    test.run()
    button(test, "Révéler mon destinataire").click().run()
    assert not test.exception
    recipient = store.personal(p["token"])["recipient"]["name"]
    assert recipient in [x.value for x in test.subheader]
    assert not test.metric
    store.rotate(p["id"])
    test.run()
    assert test.error
    assert not test.text_area


def test_streamlit_session_expiry(store):
    test = app(store)
    test.query_params["page"] = "admin"
    test.session_state["admin_since"] = time.time() - 3601
    test.run()
    assert not test.exception
    assert not test.metric
    assert test.text_input[0].label == "Mot de passe administrateur"
