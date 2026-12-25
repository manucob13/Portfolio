import streamlit as st
from utils.auth import check_password
from utils import storage

st.set_page_config(page_title="Portfolio familiar", page_icon="💼", layout="wide")
if not check_password():
    st.stop()

if "db" not in st.session_state or st.sidebar.button("Recargar datos"):
    try:
        st.session_state.db, st.session_state.sha = storage.cargar()
    except Exception as e:
        st.error(f"No se pudieron leer tus datos: {e}")
        st.stop()

st.navigation([
    st.Page("paginas/visual.py", title="Portfolio", icon="📊", default=True),
    st.Page("paginas/datos.py", title="Datos", icon="✏️"),
]).run()
