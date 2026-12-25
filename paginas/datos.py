import copy, uuid
from datetime import date
import pandas as pd
import streamlit as st
from utils import storage
from utils.importar import importar
from utils.calculo import valorar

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

st.subheader("Tus componentes")
tabla, _ = valorar(db)
ahora = tabla.iloc[-1].dropna().to_dict() if not tabla.empty else {}
ICONOS = {"Super": "🏦", "Bonos": "📜", "Acciones y fondos": "📈", "Efectivo y cuentas": "💵"}

a, b = st.columns([2, 3])
buscar = a.text_input("Buscar", placeholder="Nombre, persona o grupo").lower()
ver = b.radio("Mostrar", ["Con saldo", "Sin saldo o archivados", "Todos"], horizontal=True)

def con_saldo(c):
    return c["activo"] and abs(ahora.get(c["id"], 0)) > 0.5

lista = [c for c in comps
         if buscar in f"{c['nombre']} {c['persona']} {c['grupo']}".lower()
         and (ver == "Todos" or con_saldo(c) == (ver == "Con saldo"))]
lista.sort(key=lambda c: -ahora.get(c["id"], 0))
if not lista:
    st.info("No hay componentes con ese filtro.")

for n, c in enumerate(lista):
    if n % 3 == 0:
        columnas = st.columns(3)
    k = f"{c['id']}{v}"
    with columnas[n % 3].container(border=True):
        st.markdown(f"#### {ICONOS.get(c['tipo'], '💼')} {c['nombre']}")
        valor = ahora.get(c["id"])
        st.markdown("## Sin precio" if valor is None and c["valores"] else f"## {valor or 0:,.0f} AUD")
        st.markdown(f":blue-badge[{c['persona']}] :green-badge[{c['tipo']}] "
                    f":orange-badge[{c['grupo'] or 'Sin grupo'}] :gray-badge[{c['moneda']}]")
        x, y = st.columns(2)
        with x.popover("✏️ Editar", use_container_width=True):
            with st.form(f"e{k}"):
                campos = {campo: st.text_input(campo.capitalize(), c[campo], key=f"{campo}{k}")
                          for campo in ["nombre", "persona", "tipo", "grupo", "moneda", "ticker"]}
                campos["activo"] = st.checkbox("Activo", c["activo"], key=f"a{k}")
                if st.form_submit_button("Guardar cambios"):
                    if not campos["nombre"].strip():
                        st.error("El nombre no puede estar vacío.")
                    else:
                        c.update({i: t.strip() if isinstance(t, str) else t for i, t in campos.items()})
                        guardar(db)
        with y.popover("🗑️ Borrar", use_container_width=True):
            st.write(f"Se borrará **{c['nombre']}** con todo su historial.")
            if st.button("Sí, borrar", key=f"d{k}", type="primary"):
                db["componentes"] = [o for o in comps if o["id"] != c["id"]]
                db["flujos"] = [f for f in db["flujos"] if f["id"] != c["id"]]
                guardar(db)

st.divider()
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
