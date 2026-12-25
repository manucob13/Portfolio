import base64, hashlib, json
import requests
import streamlit as st

ARCHIVO = "portfolio.json"

def _cfg():
    g = st.secrets["github"]
    repo = f"https://api.github.com/repos/{g['repo_owner']}/{g['repo_name']}"
    return repo, {"Authorization": f"Bearer {g['token']}"}, g.get("branch", "main")

def cargar():
    """Devuelve (datos, sha). (None, None) solo si el archivo aún no existe."""
    repo, h, rama = _cfg()
    r = requests.get(repo, headers=h, timeout=20)
    r.raise_for_status()
    if not r.json().get("private"):
        raise RuntimeError("El repositorio de datos debe ser privado.")
    r = requests.get(f"{repo}/contents/{ARCHIVO}", params={"ref": rama}, timeout=30,
                     headers={**h, "Accept": "application/vnd.github.raw+json"})
    if r.status_code == 404:
        return None, None
    r.raise_for_status()
    sha = hashlib.sha1(b"blob %d\0" % len(r.content) + r.content).hexdigest()
    return json.loads(r.content), sha

def guardar(db):
    repo, h, rama = _cfg()
    texto = json.dumps(db, ensure_ascii=False, separators=(",", ":")).encode()
    cuerpo = {"message": "Actualizar portfolio", "branch": rama,
              "content": base64.b64encode(texto).decode()}
    if st.session_state.sha:
        cuerpo["sha"] = st.session_state.sha
    r = requests.put(f"{repo}/contents/{ARCHIVO}", headers=h, json=cuerpo, timeout=40)
    if r.status_code not in (200, 201):
        st.error(f"No se guardó (error {r.status_code}). Pulsa «Recargar datos» y repite el cambio.")
        return False
    st.session_state.db, st.session_state.sha = db, r.json()["content"]["sha"]
    return True
