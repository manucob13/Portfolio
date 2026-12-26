import streamlit as st
from utils.auth import check_password
from utils import storage

st.set_page_config(page_title="Portfolio Global KAyMA", page_icon="💼", layout="wide", initial_sidebar_state="expanded")
if not check_password():
    st.stop()

# Ya dentro: sin barra lateral y con todo más compacto
st.markdown("""<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"] {display:none}
.block-container {padding:3rem 1rem 1rem !important; max-width:100% !important}
[class*="st-key-group_"] {padding:.6rem}
[data-testid="stVerticalBlock"] {gap:.45rem}
h1 {font-size:1.6rem !important; padding:0 !important}
h2 {font-size:1.3rem !important; padding:.3rem 0 !important}
h3 {font-size:1.1rem !important; padding:.3rem 0 !important}
hr {margin:.6rem 0 !important}
</style>""", unsafe_allow_html=True)

_, derecha = st.columns([6, 1])
if derecha.button("🔄 Recargar", width="stretch") or "db" not in st.session_state:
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
    ejecutar("paginas/datos.py")

st.navigation([st.Page(pagina, title="Portfolio", icon="📊")], position="hidden").run()
