import copy, uuid
from html import escape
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

tabla, _ = valorar(db)
ahora = tabla.iloc[-1].dropna().to_dict() if not tabla.empty else {}
ICONOS = {"Super": "🏦", "Bonos": "📜", "Acciones y fondos": "📈", "Efectivo y cuentas": "💵"}
COLORES = {"Azul": "#4C9BE8", "Verde": "#3CB98B", "Naranja": "#F0934E", "Morado": "#9B7EDE",
           "Rosa": "#E56B9F", "Amarillo": "#E3B341"}
GRIS = "#8A8F98"

grupos = db.setdefault("grupos", [])
for c in comps:
    if c["grupo"] and c["grupo"] not in [g["nombre"] for g in grupos]:
        grupos.append({"nombre": c["grupo"], "icono": "📁", "color": GRIS})

def vale(c):
    return max(ahora.get(c["id"], 0), 0) if c["activo"] else 0

total = sum(vale(c) for c in comps) or 1

def suma(nombre):
    return sum(vale(c) for c in comps if c["grupo"] == nombre)

todos = grupos + [{"nombre": "", "icono": "📥", "color": GRIS}]
barra = "".join(f'<div style="width:{suma(g["nombre"])/total:.2%};background:{g["color"]}"></div>' for g in todos)
st.markdown(f'<div style="font-size:2.4rem;font-weight:700">{total:,.0f} AUD</div>'
            f'<div style="display:flex;height:18px;border-radius:9px;overflow:hidden;margin-bottom:1rem">{barra}</div>',
            unsafe_allow_html=True)

a, b, d = st.columns([1, 2, 3])
with a.popover("➕ Crear grupo", use_container_width=True):
    with st.form("grupo_nuevo", clear_on_submit=True):
        nombre = st.text_input("Nombre del grupo").strip()
        icono = st.selectbox("Icono", ["👨‍👩‍👧", "👨", "👩", "🏦", "📈", "💵", "🏢", "🌏", "📁"])
        color = st.selectbox("Color", list(COLORES))
        if st.form_submit_button("Crear"):
            if not nombre or nombre in [g["nombre"] for g in grupos]:
                st.error("Escribe un nombre que no exista.")
            else:
                grupos.append({"nombre": nombre, "icono": icono, "color": COLORES[color]})
                guardar(db)
buscar = b.text_input("Buscar", placeholder="Buscar componente", label_visibility="collapsed").lower()
ver = d.radio("Mostrar", ["Con saldo", "Sin saldo o archivados", "Todos"], horizontal=True,
              label_visibility="collapsed")

def visible(c):
    con = vale(c) > 0.5 or (c["activo"] and ahora.get(c["id"], 0) < -0.5)
    return buscar in f"{c['nombre']} {c['persona']}".lower() and (ver == "Todos" or con == (ver == "Con saldo"))

def mini(c, color, base):
    k = f"{c['id']}{v}"
    valor = ahora.get(c["id"])
    cifra = "Sin precio" if valor is None and c["valores"] else f"{valor or 0:,.0f}"
    parte = vale(c) / base if base else 0
    with st.container(border=True):
        st.markdown(
            f'<div style="border-left:4px solid {color};padding-left:8px">'
            f'<div style="font-size:.85rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" '
            f'title="{escape(c["nombre"])}">{ICONOS.get(c["tipo"], "💼")} {escape(c["nombre"])}</div>'
            f'<div style="font-size:1.35rem;font-weight:700">{cifra}</div>'
            f'<div style="font-size:.75rem;opacity:.65">{escape(c["persona"])}, {c["moneda"]}, {parte:.0%}</div>'
            f'<div style="height:4px;background:{color};width:{parte:.0%};margin:4px 0 8px"></div></div>',
            unsafe_allow_html=True)
        with st.popover("Opciones", use_container_width=True):
            editar, borrar = st.tabs(["✏️ Editar", "🗑️ Borrar"])
            with editar, st.form(f"e{k}"):
                campos = {x: st.text_input(x.capitalize(), c[x], key=f"{x}{k}")
                          for x in ["nombre", "persona", "tipo", "moneda", "ticker"]}
                opciones = [""] + [g["nombre"] for g in grupos]
                campos["grupo"] = st.selectbox("Grupo", opciones, index=opciones.index(c["grupo"]),
                                               format_func=lambda x: x or "Sin grupo", key=f"g{k}")
                campos["activo"] = st.checkbox("Activo", c["activo"], key=f"a{k}")
                if st.form_submit_button("Guardar cambios") and campos["nombre"].strip():
                    c.update({i: t.strip() if isinstance(t, str) else t for i, t in campos.items()})
                    guardar(db)
            with borrar:
                st.write("Se borrará con todo su historial.")
                if st.button("Sí, borrar", key=f"d{k}", type="primary"):
                    db["componentes"] = [o for o in comps if o["id"] != c["id"]]
                    db["flujos"] = [f for f in db["flujos"] if f["id"] != c["id"]]
                    guardar(db)

for g in todos:
    nombre = g["nombre"]
    miembros = [c for c in comps if c["grupo"] == nombre]
    lista = sorted([c for c in miembros if visible(c)], key=lambda c: -vale(c))
    if not nombre and not lista:
        continue
    subtotal = suma(nombre)
    with st.container(border=True):
        st.markdown(
            f'<div style="background:{g["color"]}26;border-top:5px solid {g["color"]};border-radius:8px;'
            f'padding:10px 16px;margin-bottom:8px;display:flex;justify-content:space-between;flex-wrap:wrap">'
            f'<span style="font-size:1.4rem;font-weight:700">{g["icono"]} {escape(nombre or "Sin grupo")}</span>'
            f'<span style="font-size:1.4rem;font-weight:700">{subtotal:,.0f} AUD '
            f'<small style="opacity:.6">{subtotal/total:.0%}</small></span></div>', unsafe_allow_html=True)
        if nombre:
            x, y, _ = st.columns([2, 1, 3])
            with x.popover("Elegir componentes", use_container_width=True):
                nombres = {c["id"]: c["nombre"] for c in comps}
                with st.form(f"m{nombre}{v}"):
                    sel = st.multiselect("En este grupo", list(nombres), [c["id"] for c in miembros],
                                         format_func=nombres.get)
                    nuevo_nombre = st.text_input("Nombre del grupo", nombre).strip()
                    if st.form_submit_button("Guardar grupo"):
                        if nuevo_nombre != nombre and nuevo_nombre in [o["nombre"] for o in grupos]:
                            st.error("Ya existe un grupo con ese nombre.")
                        elif nuevo_nombre:
                            for c in comps:
                                if c["id"] in sel:
                                    c["grupo"] = nuevo_nombre
                                elif c["grupo"] == nombre:
                                    c["grupo"] = ""
                            g["nombre"] = nuevo_nombre
                            guardar(db)
            with y.popover("🗑️", use_container_width=True):
                st.write("Se borra el grupo. Los componentes quedan «Sin grupo».")
                if st.button("Borrar grupo", key=f"bg{nombre}{v}"):
                    for c in miembros:
                        c["grupo"] = ""
                    grupos.remove(g)
                    guardar(db)
        for n, c in enumerate(lista):
            if n % 5 == 0:
                columnas = st.columns(5)
            with columnas[n % 5]:
                mini(c, g["color"], subtotal)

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
