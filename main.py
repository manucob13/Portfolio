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

def pagina():
    def ejecutar(ruta):  # el diccionario sigue vivo para las ventanas emergentes
        with open(ruta, encoding="utf-8") as f:
            exec(compile(f.read(), ruta, "exec"), {"__name__": ruta})

    db = st.session_state.db
    if db and any(c["valores"] for c in db["componentes"]):
        ejecutar("paginas/visual.py")
        st.divider()
        st.header("Tus cuentas y datos")
    ejecutar("paginas/datos.py")

st.navigation([st.Page(pagina, title="Portfolio", icon="📊")], position="hidden").run()
