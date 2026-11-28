"""Entrée Streamlit : administration et espace personnel sur lien signé."""
import os
import time
from urllib.parse import urlencode, urlsplit

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from database import Store
from config import local_settings

st.set_page_config(page_title="Secret Santa · 2026", page_icon="🎁", layout="centered")


def setting(key):
    if os.environ.get(key):
        return os.environ[key]
    try:
        value = st.secrets.get(key, "")
        if value:
            return str(value)
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        pass
    return local_settings().get(key) or ""


@st.cache_resource(show_spinner=False)
def get_store(url, secret, schema_url):
    return Store(url, secret, schema_url)


def personal_page(store, token):
    try:
        person = store.personal(token)
    except ValueError as exc:
        st.error(str(exc))
        st.info("Demande un nouveau lien à l’organisateur.")
        return
    st.caption("TON ESPACE PERSONNEL")
    st.title(f"Bonjour {person['name']} 🎄")
    st.write("Un peu d’inspiration, beaucoup de petites attentions.")
    st.caption("Garde ce lien pour toi : il donne accès à ton tirage et à ta liste.")
    wishes_tab, recipient_tab = st.tabs(["✍️ Mes souhaits", "🎁 Mon destinataire"])
    with wishes_tab:
        st.subheader("Qu’est-ce qui te ferait plaisir ?")
        st.write("Des idées, des liens, tes tailles, tes goûts… Aide ton Santa à viser juste.")
        with st.form(f"wishes_{token}"):
            wishes = st.text_area("Ma liste de souhaits", value=person["wishlist"], height=220,
                                  max_chars=5000, placeholder="Un livre, du chocolat, une surprise faite maison…")
            saved = st.form_submit_button("Enregistrer ma liste", type="primary")
        if saved:
            store.save_wishes(token, wishes)
            st.success("Ta liste est enregistrée. Tu peux la modifier à tout moment.")
    with recipient_tab:
        recipient = person["recipient"]
        if recipient is None:
            st.info("Le tirage n’a pas encore eu lieu. Tu peux déjà préparer ta liste !")
        else:
            st.subheader("Tu offres un cadeau à…")
            if st.button("Révéler mon destinataire", type="primary"):
                st.session_state["revealed_token"] = token
            if st.session_state.get("revealed_token") == token:
                with st.container(border=True):
                    st.subheader(recipient["name"])
                    st.write("Sa liste de souhaits")
                    if recipient["wishlist"]:
                        # Texte brut : aucun HTML ni contenu embarqué des participants.
                        st.text(recipient["wishlist"])
                    else:
                        st.info("Sa liste est encore vide. Repasse un peu plus tard.")
            if st.button("Actualiser les souhaits"):
                st.rerun()


def admin_page(store, password_hash, base_url):
    st.caption("LE COIN DE L’ORGANISATEUR")
    st.title("L’atelier du Secret Santa 🎁")
    now = time.time()
    if now - st.session_state.get("admin_since", 0) >= 3600:
        st.session_state.pop("admin_since", None)
        with st.form("login", clear_on_submit=True):
            password = st.text_input("Mot de passe administrateur", type="password", max_chars=256)
            submit = st.form_submit_button("Entrer dans l’atelier", type="primary")
        if submit:
            if store.login(password, password_hash, now):
                st.session_state.admin_since = now
                st.rerun()
            else:
                st.error("Connexion refusée. Vérifie le mot de passe ; après plusieurs essais, patiente une minute.")
        return

    if st.button("Se déconnecter"):
        st.session_state.clear()
        st.rerun()
    state = store.status()
    roster = store.roster()
    a, b, c = st.columns(3)
    a.metric("Participants", len(roster))
    b.metric("Listes remplies", sum(p["has_wishes"] for p in roster))
    c.metric("Tirage", "Effectué ✓" if state["drawn"] else "À préparer")
    st.divider()
    if not state["drawn"]:
        st.subheader("1 · Inviter les participants")
        with st.form("add", clear_on_submit=True):
            name = st.text_input("Prénom ou nom", max_chars=100, placeholder="Camille")
            add = st.form_submit_button("Ajouter le participant", type="primary")
        if add:
            try:
                store.add(name)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    else:
        st.success("Le tirage est enregistré. Les participants sont maintenant figés.")
        st.caption("Effectué le " + state["drawn_at"][:10] + ". Les listes restent modifiables.")

    if roster:
        st.subheader("Les invitations personnelles")
        st.write("Copie et transmets chaque lien uniquement à la personne concernée.")
        st.caption("Ces liens donnent accès aux espaces personnels. L’administrateur qui les détient peut aussi les ouvrir.")
        for person in roster:
            with st.expander(person["name"] + (" · liste remplie ✓" if person["has_wishes"] else " · liste à compléter")):
                link = base_url.rstrip("/") + "/?" + urlencode({"token": person["token"]})
                st.code(link, language=None)
                with st.popover("Remplacer ce lien"):
                    st.write("L’ancien lien cessera immédiatement de fonctionner.")
                    if st.button("Révoquer et créer un nouveau lien", key="rotate_" + person["id"]):
                        store.rotate(person["id"])
                        st.rerun()
                if not state["drawn"]:
                    with st.popover("Retirer le participant"):
                        st.write("Sa liste et son accès seront supprimés.")
                        if st.button("Confirmer la suppression", key="remove_" + person["id"]):
                            store.remove(person["id"])
                            st.rerun()
    else:
        st.info("Ajoute ton premier participant pour créer son lien personnel.")

    if not state["drawn"]:
        st.divider()
        st.subheader("2 · Laisser la magie opérer")
        st.write("Chacun offre et reçoit un cadeau. Personne ne peut se tirer soi-même.")
        st.caption("Au moins 3 participants. Les listes peuvent être remplies avant ou après le tirage.")
        confirm = st.checkbox("La liste des participants est complète. Je confirme le tirage définitif.")
        if st.button("🎲 Lancer le tirage", type="primary", disabled=len(roster) < 3 or not confirm):
            try:
                store.draw()
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def main():
    url, password_hash, secret, base_url = [setting(k) for k in (
        "DATABASE_URL", "ADMIN_PASSWORD_HASH", "TOKEN_SECRET", "APP_BASE_URL")]
    if not all((url, password_hash, secret, base_url)):
        st.title("Secret Santa 🎁")
        st.info("L’application attend sa configuration. Consulte le README pour renseigner les secrets Streamlit.")
        return
    parsed = urlsplit(base_url)
    if len(secret) < 32 or not password_hash.startswith("pbkdf2_sha256$600000$") or parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
        st.error("Configuration invalide : vérifier le hachage admin, TOKEN_SECRET et APP_BASE_URL (URL racine de l’application).")
        return
    try:
        schema_url = setting("DATABASE_URL_UNPOOLED") if url.startswith(("postgres://", "postgresql")) else ""
        store = get_store(url, secret, schema_url)
        if st.query_params.get("page") == "admin":
            admin_page(store, password_hash, base_url)
        elif token := st.query_params.get("token"):
            personal_page(store, token)
        else:
            st.caption("UN CADEAU, UNE SURPRISE, UN SOURIRE")
            st.title("Le Secret Santa 2026 🎄")
            st.write("Prépare ta liste de souhaits et découvre à qui tu offriras un cadeau.")
            with st.container(border=True):
                st.subheader("Tu participes ?")
                st.write("Ouvre le lien personnel transmis par l’organisateur pour accéder à ton espace.")
            st.link_button("Accès organisateur", "/?page=admin")
    except SQLAlchemyError:
        st.error("La base de données est momentanément indisponible. Réessaie dans quelques instants ; si cela persiste, contacte l’organisateur.")
    st.divider()
    st.caption("Secret Santa 2026 · Les plus beaux cadeaux commencent par une attention.")


main()
