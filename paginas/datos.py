import copy, uuid
from datetime import date
import pandas as pd
import streamlit as st
from utils import storage
from utils.importar import importar

st.title("Datos")

def guardar(nuevo):
    if storage.guardar(nuevo):
        st.rerun()

if st.session_state.db is None:
    with st.expander("Importación inicial desde XML (solo una vez)", expanded=True):
        xml = st.file_uploader("Archivo XML", type="xml")
        if xml and st.button("Importar y guardar"):
            guardar(importar(xml.getvalue()))
    if st.button("Empezar sin datos"):
        guardar({"componentes": [], "flujos": []})
    st.stop()

db = copy.deepcopy(st.session_state.db)
comps = db["componentes"]
v = st.session_state.sha  # reinicia los formularios tras guardar

with st.expander("Añadir un componente"):
    with st.form("nuevo", clear_on_submit=True):
        nombre = st.text_input("Nombre")
        persona = st.text_input("Persona o entidad")
        tipo = st.text_input("Tipo (Super, Bonos, Acciones y fondos...)")
        grupo = st.text_input("Grupo (opcional)")
        moneda = st.selectbox("Moneda", ["AUD", "USD", "EUR", "GBP"])
        clase = st.radio("Se actualiza con", ["Saldo", "Unidades y precio"], horizontal=True)
        ticker = st.text_input("Ticker de Yahoo (opcional, p. ej. VHY.AX)")
        if st.form_submit_button("Añadir") and nombre.strip():
            comps.append({"id": uuid.uuid4().hex, "nombre": nombre.strip(), "persona": persona or "Sin asignar",
                          "tipo": tipo or "Otros", "grupo": grupo, "moneda": moneda, "ticker": ticker.strip(),
                          "activo": True, "clase": "saldo" if clase == "Saldo" else "valor",
                          "valores": {}, "precios": {}})
            guardar(db)
if not comps:
    st.stop()

st.subheader("Nombres y grupos")
st.caption("Edita las celdas. Desmarca «activo» para sacar algo del reparto actual sin perder su historial.")
cols = ["nombre", "persona", "tipo", "grupo", "moneda", "ticker", "activo"]
editado = st.data_editor(pd.DataFrame(comps)[cols], hide_index=True, key=f"c{v}")
if st.button("Guardar nombres y grupos"):
    for c, fila in zip(comps, editado.to_dict("records")):
        c.update({k: (x if k == "activo" else str(x or "").strip()) for k, x in fila.items()})
    guardar(db)

with st.expander("Borrar componentes"):
    nombres = {c["id"]: f"{c['nombre']} ({c['moneda']})" for c in comps}
    fuera = st.multiselect("Componentes a borrar", list(nombres), format_func=nombres.get)
    st.caption("Se borra también su historial, y cambian las gráficas del pasado. "
               "Si solo quieres ocultarlo del reparto actual, desmarca «activo».")
    seguro = st.checkbox("Confirmo que quiero borrarlos", key=f"ok{v}")
    if st.button("Borrar", disabled=not (fuera and seguro)):
        db["componentes"] = [c for c in comps if c["id"] not in fuera]
        db["flujos"] = [f for f in db["flujos"] if f["id"] not in fuera]
        guardar(db)

st.subheader("Actualizar valores")
i = st.selectbox("Componente", range(len(comps)),
                 format_func=lambda i: f"{comps[i]['nombre']} ({comps[i]['moneda']})")
c = comps[i]
etiqueta = "saldo" if c["clase"] == "saldo" else "unidades totales"

def editor(campo, titulo):
    df = pd.DataFrame({"fecha": pd.to_datetime(list(c[campo])).date, titulo: list(c[campo].values())})
    df = st.data_editor(df.sort_values("fecha", ascending=False), num_rows="dynamic", hide_index=True,
                        key=f"{campo}{c['id']}{v}", column_config={
                            "fecha": st.column_config.DateColumn(required=True),
                            titulo: st.column_config.NumberColumn(required=True, format="%.4f")})
    return {f.isoformat(): float(x) for f, x in df.dropna().itertuples(index=False)}

st.caption(f"Añade una fila con la fecha y el {etiqueta}, o corrige una existente.")
valores = editor("valores", etiqueta)
precios = c["precios"]
if c["clase"] == "valor":
    with st.expander("Precios manuales (si Yahoo no tiene este valor)"):
        precios = editor("precios", "precio")
if st.button("Guardar valores"):
    c["valores"], c["precios"] = valores, precios
    guardar(db)

with st.expander("Registrar un dividendo o interés"):
    with st.form("flujo", clear_on_submit=True):
        fecha = st.date_input("Fecha", date.today())
        clase = st.selectbox("Tipo", ["DIVIDENDS", "INTEREST"])
        importe = st.number_input(f"Importe ({c['moneda']})", min_value=0.0)
        st.caption("Solo se anota como ingreso; si cambia un saldo, actualízalo arriba.")
        if st.form_submit_button("Registrar") and importe:
            db["flujos"].append({"id": c["id"], "fecha": fecha.isoformat(), "tipo": clase, "importe": importe})
            guardar(db)
