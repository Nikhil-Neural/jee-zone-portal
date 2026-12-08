import hmac
import os
import streamlit as st
from dotenv import load_dotenv

load_dotenv()


def _get_credential(key: str, default: str) -> str:
    """Pehle .env se credential leta hai, phir Streamlit Cloud secrets se fallback karta hai."""
    val = os.getenv(key)
    if val:
        return val
    try:
        return st.secrets[key]
    except Exception:
        return default


def require_login() -> bool:
    """Login screen dikhata hai. Jab tak sahi login na ho, aage ka app nahi khulega."""
    if st.session_state.get("authenticated", False):
        return True

    st.markdown("## 🏫 School Receptionist Portal")
    st.caption("Data dekhne aur update karne ke liye staff login karein.")

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.form("login_form"):
            username = st.text_input("Username", placeholder="admin")
            password = st.text_input("Password", type="password", placeholder="Password daalein")
            submitted = st.form_submit_button("Login", type="primary", use_container_width=True)

            if submitted:
                valid_user = _get_credential("ADMIN_USERNAME", "admin")
                valid_pass = _get_credential("ADMIN_PASSWORD", "school123")

                user_ok = hmac.compare_digest(username.strip(), valid_user)
                pass_ok = hmac.compare_digest(password, valid_pass)

                if user_ok and pass_ok:
                    st.session_state["authenticated"] = True
                    st.session_state["logged_in_user"] = username.strip()
                    st.rerun()
                else:
                    st.error("Galat Username ya Password. Dobara try karein.")

    return False


def logout_button():
    """Sidebar mein logout button dikhata hai."""
    if st.sidebar.button("🚪 Logout", use_container_width=True):
        st.session_state["authenticated"] = False
        st.session_state.pop("logged_in_user", None)
        st.rerun()