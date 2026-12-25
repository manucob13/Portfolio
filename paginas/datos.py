import copy, uuid
from datetime import date
from html import escape
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from utils import storage
from utils.calculo import valorar
from utils.importar import importar

def guardar(nuevo):
    if storage.guardar(nuevo):
        st.rerun()

if st.session_state.db is None:
    st.title("Datos")
    with st.expander("Importación inicial desde XML (solo una vez)", expanded=True):
        xml = st.file_uploader("Archivo XML", type="xml")
        if xml and st.button("Importar y guardar"):
            guardar(importar(xml.getvalue()))
    st.stop()

db = copy.deepcopy(st.session_state.db)
comps, grupos = db["componentes"], db.setdefault("grupos", [])
v = st.session_state.sha
COLORES = {"Azul": "#4C9BE8", "Verde": "#3CB98B", "Naranja": "#F0934E", "Morado": "#9B7EDE",
           "Rosa": "#E56B9F", "Amarillo": "#E3B341"}
TIPOS = {"Super": ("🏦", "#4C9BE8"), "Acciones y fondos": ("📈", "#3CB98B"),
         "Efectivo y cuentas": ("💵", "#F0934E"), "Bonos": ("📜", "#9B7EDE")}
for c in comps:
    if c["grupo"] and c["grupo"] not in [g["nombre"] for g in grupos]:
        grupos.append({"nombre": c["grupo"], "icono": "📁", "color": "#E56B9F"})
tabla, _ = valorar(db)
ahora = tabla.iloc[-1].dropna().to_dict() if not tabla.empty else {}

def vale(c):
    return max(ahora.get(c["id"], 0), 0) if c["activo"] else 0

@st.dialog("Componente")
def ficha(c):
    st.markdown(f"### {escape(c['nombre'])}")
    valor, datos, borrar = st.tabs(["💰 Actualizar valor", "✏️ Editar", "🗑️ Borrar"])
    with valor, st.form("valor"):
        fecha = st.date_input("Fecha", date.today())
        que = f"Saldo ({c['moneda']})" if c["clase"] == "saldo" else "Unidades totales que tienes"
        ultimo = c["valores"][max(c["valores"])] if c["valores"] else 0.0
        n = st.number_input(que, value=float(ultimo), format="%.4f")
        if st.form_submit_button("Guardar valor", type="primary"):
            c["valores"][fecha.isoformat()] = n
            guardar(db)
    with datos, st.form("datos"):
        campos = {x: st.text_input(x.capitalize(), c[x])
                  for x in ["nombre", "persona", "tipo", "moneda", "ticker"]}
        opciones = [""] + [g["nombre"] for g in grupos]
        campos["grupo"] = st.selectbox("Grupo", opciones, opciones.index(c["grupo"]),
                                       format_func=lambda x: x or "Sin grupo")
        campos["activo"] = st.checkbox("Activo", c["activo"])
        if st.form_submit_button("Guardar cambios") and campos["nombre"].strip():
            c.update({i: t.strip() if isinstance(t, str) else t for i, t in campos.items()})
            guardar(db)
    with borrar:
        st.write("Se borrará con todo su historial.")
        if st.button("Sí, borrar", type="primary"):
            db["componentes"] = [o for o in comps if o["id"] != c["id"]]
            db["flujos"] = [f for f in db["flujos"] if f["id"] != c["id"]]
            guardar(db)

@st.dialog("Grupo")
def ficha_grupo(g=None, sugerido="", ids=(), icono_s="👨‍👩‍👧", color_s=None):
    actual = g["nombre"] if g else ""
    nombres = {c["id"]: c["nombre"] for c in comps}
    with st.form("grupo"):
        nombre = st.text_input("Nombre", actual or sugerido).strip()
        icono = st.text_input("Icono (un emoji)", g["icono"] if g else icono_s)
        colores = list(COLORES.values())
        color = st.selectbox("Color", list(COLORES),
                             colores.index(g["color"] if g else color_s) if (g["color"] if g else color_s) in colores else 0)
        sel = st.multiselect("Componentes", list(nombres),
                             [c["id"] for c in comps if g and c["grupo"] == actual] if g else list(ids), format_func=nombres.get)
        if st.form_submit_button("Guardar grupo", type="primary"):
            if not nombre or (nombre != actual and nombre in [o["nombre"] for o in grupos]):
                st.error("Escribe un nombre que no exista.")
            else:
                for c in comps:
                    if c["id"] in sel:
                        c["grupo"] = nombre
                    elif g and c["grupo"] == actual:
                        c["grupo"] = ""
                nuevo = {"nombre": nombre, "icono": icono, "color": COLORES[color]}
                if g:
                    g.update(nuevo)
                else:
                    grupos.append(nuevo)
                guardar(db)
    if g and st.button("Borrar grupo (los componentes se conservan)"):
        for c in comps:
            if c["grupo"] == actual:
                c["grupo"] = ""
        grupos.remove(g)
        guardar(db)

@st.dialog("Nuevo componente")
def nuevo_componente():
    with st.form("nuevo"):
        nombre = st.text_input("Nombre").strip()
        persona = st.text_input("Persona o entidad")
        tipo = st.selectbox("Tipo", list(TIPOS))
        moneda = st.selectbox("Moneda", ["AUD", "USD", "EUR", "GBP"])
        clase = st.radio("Se actualiza con", ["Saldo", "Unidades y precio"], horizontal=True)
        ticker = st.text_input("Ticker de Yahoo (opcional)").strip()
        if st.form_submit_button("Añadir", type="primary") and nombre:
            comps.append({"id": uuid.uuid4().hex, "nombre": nombre, "persona": persona or "Sin asignar",
                          "tipo": tipo, "grupo": "", "moneda": moneda, "ticker": ticker, "activo": True,
                          "clase": "saldo" if clase == "Saldo" else "valor", "valores": {}, "precios": {}})
            guardar(db)

# Columnas: tus grupos y, para lo que no tenga grupo, una por tipo
columnas = [(g["icono"], g["nombre"], g["color"], g, [c for c in comps if c["grupo"] == g["nombre"]])
            for g in grupos]
sueltos = [c for c in comps if not c["grupo"]]
for tipo in dict.fromkeys(c["tipo"] for c in sueltos):
    icono, color = TIPOS.get(tipo, ("💼", "#E3B341"))
    columnas.append((icono, tipo, color, None, [c for c in sueltos if c["tipo"] == tipo]))

total = sum(vale(c) for c in comps)
con_valor = [(n, col, sum(vale(c) for c in m)) for _, n, col, _, m in columnas]
con_valor = [x for x in con_valor if x[2] > 0]
rosco = go.Figure(go.Pie(labels=[x[0] for x in con_valor], values=[x[2] for x in con_valor], hole=0.72,
                         marker_colors=[x[1] for x in con_valor], textinfo="percent"))
rosco.update_layout(height=300, margin=dict(t=10, b=10, l=10, r=10), paper_bgcolor="rgba(0,0,0,0)",
                    annotations=[dict(text=f"<b>{total:,.0f}</b><br>AUD", showarrow=False, font_size=24)])
st.plotly_chart(rosco)

a, b, d = st.columns([1, 1, 2])
if a.button("➕ Componente", width="stretch"):
    nuevo_componente()
if b.button("🗂️ Nuevo grupo", width="stretch"):
    ficha_grupo()
todo = d.toggle("Mostrar también lo que no tiene saldo")

css = []
visibles = []
for col in columnas:
    lista = sorted([c for c in col[4] if todo or (c["activo"] and abs(ahora.get(c["id"], 0)) > 0.5)],
                   key=lambda c: -vale(c))
    if lista or col[3]:
        visibles.append((*col[:4], lista, sum(vale(c) for c in col[4])))
visibles.sort(key=lambda x: -x[5])

for i, (icono, nombre, color, g, lista, suma) in enumerate(visibles):
    if i % 4 == 0:
        fila = st.columns(4)
    with fila[i % 4]:
        with st.container(key=f"head_{i}"):
            st.markdown(f'<div style="background:{color};color:#111;border-radius:14px;padding:12px 48px 12px 14px">'
                        f'<div style="font-weight:600">{escape(icono)} {escape(nombre)}</div>'
                        f'<div style="font-size:1.6rem;font-weight:800">{suma:,.0f}</div>'
                        f'<div style="font-size:.8rem">{suma / total if total else 0:.0%} del total</div></div>',
                        unsafe_allow_html=True)
            if st.button("✏️", key=f"g_{i}", type="tertiary"):
                if g:
                    ficha_grupo(g)
                else:  # columna automática: al guardar pasa a ser un grupo tuyo
                    ficha_grupo(None, nombre, [c["id"] for c in comps if not c["grupo"] and c["tipo"] == nombre],
                                icono, color)
        css.append(f".st-key-head_{i}{{position:relative}} .st-key-head_{i} .st-key-g_{i}"
                   "{position:absolute;top:8px;right:8px;width:auto!important;z-index:2}"
                   f".st-key-g_{i} button{{background:#ffffffcc;border-radius:50%;width:36px;height:36px;padding:0}}")
        for c in lista:
            k = f"card_{c['id']}"
            css.append(f".st-key-{k} button{{justify-content:flex-start;text-align:left;border:0;"
                       f"border-left:5px solid {color};background:{color}1f;border-radius:10px;padding:8px 40px 8px 12px;position:relative}}"
                       f".st-key-{k} button::after{{content:'✏️';position:absolute;top:8px;right:10px;font-size:.9rem}}"
                       f".st-key-{k} button strong{{display:block;text-align:left}}"
                       f".st-key-{k} button p{{text-align:left}}")
            titulo = "".join("\\" + x if x in "*_[]$~`:" else x for x in c["nombre"])
            valor = ahora.get(c["id"])
            cifra = "Sin precio" if valor is None and c["valores"] else f"{valor or 0:,.0f}"
            if st.button(f"{titulo}\n\n**{cifra}**", key=k, width="stretch"):
                ficha(c)
st.markdown(f"<style>{''.join(css)} [class*='st-key-card_'] button strong{{font-size:1.3rem}}</style>",
            unsafe_allow_html=True)

with st.expander("Historial y dividendos"):
    if comps:
        i = st.selectbox("Componente", range(len(comps)), format_func=lambda i: comps[i]["nombre"])
        c = comps[i]

        def editor(campo, titulo):
            df = pd.DataFrame({"fecha": pd.to_datetime(list(c[campo])).date, titulo: list(c[campo].values())})
            df = st.data_editor(df.sort_values("fecha", ascending=False), num_rows="dynamic", hide_index=True,
                                key=f"{campo}{c['id']}{v}", column_config={
                                    "fecha": st.column_config.DateColumn(required=True),
                                    titulo: st.column_config.NumberColumn(required=True, format="%.4f")})
            return {f.isoformat(): float(x) for f, x in df.dropna().itertuples(index=False)}

        valores = editor("valores", "saldo" if c["clase"] == "saldo" else "unidades")
        precios = c["precios"]
        if c["clase"] == "valor" and st.checkbox("Ver precios manuales"):
            precios = editor("precios", "precio")
        if st.button("Guardar historial"):
            c["valores"], c["precios"] = valores, precios
            guardar(db)
        with st.form("flujo", clear_on_submit=True):
            fecha = st.date_input("Fecha del ingreso", date.today())
            clase = st.selectbox("Tipo", ["DIVIDENDS", "INTEREST"])
            importe = st.number_input(f"Importe ({c['moneda']})", min_value=0.0)
            if st.form_submit_button("Registrar dividendo o interés") and importe:
                db["flujos"].append({"id": c["id"], "fecha": fecha.isoformat(), "tipo": clase, "importe": importe})
                guardar(db)
