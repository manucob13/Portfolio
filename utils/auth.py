import streamlit as st

def check_password():
    if st.session_state.get("ok"):
        return True
    if "credentials" not in st.secrets:
        st.error("Faltan las credenciales en los secrets.")
        return False
    cred = st.secrets["credentials"]
    with st.sidebar.form("login"):
        usuario = st.text_input("Usuario")
        clave = st.text_input("Contraseña", type="password")
        if st.form_submit_button("Entrar"):
            if usuario == cred["username"] and clave == cred["password"]:
                st.session_state.ok = True
                st.rerun()
            st.error("Usuario o contraseña incorrectos")
    return False
