import copy, uuid
from datetime import date, datetime
from html import escape
from zoneinfo import ZoneInfo
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from utils import storage
from utils.calculo import valorar, yahoo, serie, diario
from utils.ibkr import cuenta_de, total_ibkr
from utils.importar import importar

SIDNEY = ZoneInfo("Australia/Sydney")

def fecha_hora(texto):
    f = datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone(SIDNEY)
    return f.strftime("%d/%m/%Y a las %H:%M")

@st.cache_data(show_spinner=False)
def ultimo_commit(sha):
    """Para datos guardados antes de anotar la fecha."""
    try:
        repo, h, rama = storage._cfg()
        r = requests.get(f"{repo}/commits", headers=h, timeout=20,
                         params={"path": storage.ARCHIVO, "sha": rama, "per_page": 1})
        r.raise_for_status()
        return r.json()[0]["commit"]["committer"]["date"]
    except Exception:
        return None

def guardar(nuevo):
    momento = datetime.now(SIDNEY).isoformat(timespec="minutes")
    antes = st.session_state.db
    if antes is not None:
        viejos = {c["id"]: c for c in antes["componentes"]}
        for c in nuevo["componentes"]:
            viejo = viejos.get(c["id"])
            if viejo is None or {**viejo, "grupo": 0, "modificado": 0} != {**c, "grupo": 0, "modificado": 0}:
                c["modificado"] = momento
    nuevo["modificado"] = momento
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

def cambio_aud(moneda, dias):
    """AUD que vale una unidad de la moneda en cada día."""
    if moneda == "AUD":
        return pd.Series(1.0, index=dias)
    t = yahoo(f"{moneda}AUD=X", dias[0] - pd.Timedelta(days=14))
    return diario(t, dias).bfill()

def pasar_a_importe(c, divisa):
    """Convierte el historial a importes en la divisa elegida."""
    if c["clase"] == "saldo" and divisa == c["moneda"]:
        return True
    if c["valores"]:
        dias = pd.date_range(min(c["valores"]), pd.Timestamp.today().normalize())
        importes = diario(serie(c["valores"]), dias)
        if c["clase"] == "valor":
            precios = serie(c["precios"])
            if c["ticker"]:
                precios = yahoo(c["ticker"], dias[0]).combine_first(precios)
            importes = importes * diario(precios, dias)
        factor = cambio_aud(c["moneda"], dias) / cambio_aud(divisa, dias)
        if factor.isna().all():
            st.error("No hay tipo de cambio ahora mismo. Inténtalo más tarde.")
            return False
        semanal = (importes * factor).dropna().resample("W").last().dropna()
        c["valores"] = {min(f, dias[-1]).date().isoformat(): round(float(x), 2) for f, x in semanal.items()}
        for f in db["flujos"]:
            if f["id"] == c["id"]:
                f["importe"] = round(f["importe"] * float(factor.iloc[-1]), 2)
    c.update(clase="saldo", moneda=divisa, ticker="", precios={})
    return True

def actualizar_ibkr(c, secciones):
    clave = f"flex_{c['id']}"
    if st.button("🔄 Traer total de IBKR"):
        try:
            with st.spinner("Pidiendo el informe a IBKR..."):
                st.session_state[clave] = total_ibkr(secciones)
        except RuntimeError as e:
            st.session_state.pop(clave, None)
            st.error(str(e))
    if clave not in st.session_state:
        return
    total, fecha, divisa = st.session_state[clave]
    divisa = divisa or c["moneda"]
    antes, ibkr = st.columns(2)
    misma = bool(c["valores"]) and divisa == c["moneda"]
    if c["valores"]:
        antes.metric(f"En la tarjeta ({c['moneda']})", f"{c['valores'][max(c['valores'])]:,.2f}")
    ibkr.metric(f"IBKR a {fecha.strftime('%d/%m/%Y')} ({divisa})", f"{total:,.2f}")
    if misma:
        st.caption(f"Diferencia: {total - c['valores'][max(c['valores'])]:+,.2f} {divisa}")
    elif divisa != c["moneda"]:
        st.warning(f"La tarjeta está en {c['moneda']}. Al guardar pasará a {divisa}.")
    if st.button("Guardar este valor", type="primary") and pasar_a_importe(c, divisa):
        c["valores"][date.today().isoformat()] = round(total, 2)
        c["origen"] = f"IBKR del {fecha.strftime('%d/%m')}"
        del st.session_state[clave]
        guardar(db)

def actualizar_yahoo(c):
    clave = f"yahoo_{c['id']}"
    sugerido = next((t for t in ["ASX", "VHY"] if t in c["nombre"].upper()), "")
    ticker = st.text_input("Ticker de la bolsa ASX", c["ticker"] or (sugerido and sugerido + ".AX")).strip().upper()
    if ticker and "." not in ticker:
        ticker += ".AX"
    unidades = st.number_input("Número de unidades", min_value=0, step=1,
                               value=round(c["unidades"]) if c.get("unidades") else None, format="%d")
    if st.button("📥 Bajar precio de Yahoo"):
        st.session_state.pop(clave, None)
        if not ticker.endswith(".AX") or not unidades:
            st.error("Pon un ticker de la ASX y las unidades.")
        else:
            precios = yahoo(ticker, pd.Timestamp.today().normalize() - pd.Timedelta(days=14))
            if precios.empty:
                st.error(f"Yahoo no devuelve precio para {ticker} ahora mismo.")
            else:
                st.session_state[clave] = (ticker, float(precios.iloc[-1]), precios.index[-1])
    if clave not in st.session_state or st.session_state[clave][0] != ticker or not unidades:
        return
    _, precio, dia = st.session_state[clave]
    total = round(unidades * precio, 2)
    antes, nuevo = st.columns(2)
    if c["valores"]:
        antes.metric(f"En la tarjeta ({c['moneda']})", f"{c['valores'][max(c['valores'])]:,.2f}")
    nuevo.metric("Con Yahoo (AUD)", f"{total:,.2f}")
    st.caption(f"{unidades:g} unidades × ${precio:,.3f}, precio del {dia.strftime('%d/%m/%Y')}")
    if st.button("Guardar este valor", type="primary", key=f"gy{c['id']}") and pasar_a_importe(c, "AUD"):
        c["valores"][date.today().isoformat()] = total
        c.update(ticker=ticker, unidades=unidades,
                 origen=f"{unidades:g} u. × ${precio:,.2f} del {dia.strftime('%d/%m')}")
        del st.session_state[clave]
        guardar(db)

@st.dialog("Componente")
def ficha(c):
    st.markdown(f"### {escape(c['nombre'])}")
    notas = []
    if c["valores"]:
        notas.append("Último valor con fecha " + date.fromisoformat(max(c["valores"])).strftime("%d/%m/%Y"))
    if c.get("modificado"):
        notas.append("Modificado el " + fecha_hora(c["modificado"]))
    if notas:
        st.caption(". ".join(notas) + ".")
    valor, datos, borrar = st.tabs(["💰 Actualizar valor", "✏️ Editar", "🗑️ Borrar"])
    with valor:
        secciones = cuenta_de(c["nombre"])
        if secciones and c["clase"] == "saldo":
            actualizar_ibkr(c, secciones)
            st.markdown("**O escríbelo a mano**")
        elif c["clase"] == "saldo" and c["moneda"] == "AUD" and (c["tipo"] == "Acciones y fondos" or c["ticker"]):
            actualizar_yahoo(c)
            st.markdown("**O escribe el importe a mano**")
        manual = c["clase"] == "saldo" or st.radio(
            "Cómo lo actualizas", ["Unidades", "Importe a mano"], horizontal=True) == "Importe a mano"
        if manual and c["clase"] == "valor":
            st.caption("Al guardar, deja de usar unidades y precios de Yahoo. El historial se conserva como importe.")
        with st.form("valor"):
            fecha = st.date_input("Fecha", date.today())
            if manual:
                divisas = ["AUD", "USD", "EUR", "GBP"]
                divisa = st.selectbox("Divisa", divisas, divisas.index(c["moneda"]) if c["moneda"] in divisas else 0)
                n = st.number_input("Importe en la divisa elegida", value=None, format="%.2f",
                                    placeholder="Escribe el importe")
            else:
                n = st.number_input("Unidades totales que tienes", value=None, step=1, min_value=0, format="%d")
            if st.form_submit_button("Guardar valor", type="primary"):
                if n is None:
                    st.error("Escribe una cifra.")
                elif not manual or pasar_a_importe(c, divisa):
                    c["valores"][fecha.isoformat()] = n
                    c["origen"] = "a mano"
                    guardar(db)
    with datos, st.form("datos"):
        campos = {x: st.text_input(x.capitalize(), c[x])
                  for x in ["nombre", "persona", "tipo", "ticker"]}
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

SIMBOLOS = {"AUD": "$", "USD": "US$", "EUR": "€", "GBP": "£"}

def dinero(x, moneda="AUD"):
    return ("-" if x < -0.5 else "") + SIMBOLOS.get(moneda, moneda + " ") + f"{abs(x):,.0f}"

def marca(cs):
    """Fecha de la última modificación; si no consta, la del último dato."""
    cambios = [c["modificado"][:10] for c in cs if c.get("modificado")]
    datos = [max(c["valores"]) for c in cs if c["valores"]]
    if not cambios and not datos:
        return ""
    texto = "Modificado " if cambios else "Dato del "
    return texto + date.fromisoformat(max(cambios or datos)).strftime("%d/%m/%Y")

def md(texto):  # evita que Markdown interprete símbolos como $
    return "".join("\\" + x if x in "*_[]$~`:" else x for x in texto)

def original(c, aud):
    if c["clase"] == "saldo":
        return f" ({dinero(c['valores'][max(c['valores'])], c['moneda'])})"
    fx = yahoo(f"{c['moneda']}AUD=X", pd.Timestamp.today().normalize() - pd.Timedelta(days=14))
    return "" if fx.empty else f" ({dinero(aud / fx.iloc[-1], c['moneda'])})"

total = sum(vale(c) for c in comps)
a, b, d = st.columns([1, 1, 2])
if a.button("➕ Componente", width="stretch"):
    nuevo_componente()
if b.button("🗂️ Nuevo grupo", width="stretch"):
    ficha_grupo()
todo = d.toggle("Mostrar también lo que no tiene saldo")

visibles = []
for col in columnas:
    lista = sorted([c for c in col[4] if todo or (c["activo"] and abs(ahora.get(c["id"], 0)) > 0.5)],
                   key=lambda c: -vale(c))
    if lista or col[3]:
        visibles.append((*col[:4], lista, sum(vale(c) for c in col[4])))
visibles.sort(key=lambda x: -x[5])

css = []
tres = st.columns(3)
altura = [0, 0, 0]
for i, (icono, nombre, color, g, lista, suma) in enumerate(visibles):
    j = altura.index(min(altura))  # cada grupo va a la columna más corta
    altura[j] += 2 + len(lista)
    with tres[j], st.container(border=True, key=f"group_{i}"):
        with st.container(key=f"head_{i}"):
            st.markdown(
                f'<div style="background:{color};color:#111;border-radius:10px;padding:10px 48px 10px 14px">'
                f'<div style="font-weight:600">{escape(icono)} {escape(nombre)}</div>'
                f'<div style="font-size:1.6rem;font-weight:800">{dinero(suma).replace("$", "&#36;")} '
                f'<span style="font-size:.85rem;font-weight:500">{suma / total if total else 0:.0%}</span>'
                f'</div><div style="font-size:.72rem;opacity:.75">{marca(lista)}</div></div>', unsafe_allow_html=True)
            if st.button("✏️", key=f"g_{i}", type="tertiary"):
                if g:
                    ficha_grupo(g)
                else:
                    ficha_grupo(None, nombre, [c["id"] for c in comps if not c["grupo"] and c["tipo"] == nombre],
                                icono, color)
        css.append(f".st-key-head_{i}{{position:relative}} .st-key-head_{i} .st-key-g_{i}"
                   "{position:absolute;top:14px;right:10px;width:auto!important;z-index:2}"
                   f".st-key-g_{i} button{{background:#ffffffcc;border-radius:50%;width:34px;height:34px;padding:0}}")
        for c in lista:
            k = f"card_{c['id']}"
            r = f".st-key-{k} button"
            css.append(f"{r}{{position:relative;border:0;border-left:4px solid {color};background:{color}1a;"
                       f"border-radius:8px;padding:8px 36px 22px 12px}} {r} div,{r} span{{width:100%}}"
                       f"{r} p{{display:flex;justify-content:space-between;align-items:center;gap:10px;"
                       f"width:100%;text-align:left}} {r} strong{{white-space:nowrap;font-size:1.1rem}}"
                       f"{r}::after{{content:'✏️';position:absolute;right:10px;font-size:.8rem}}")
            pie = marca([c])
            if c["clase"] == "saldo" and c["valores"]:
                simbolo = SIMBOLOS.get(c["moneda"], c["moneda"] + " ")
                ultimo = f"Último: {simbolo}{c['valores'][max(c['valores'])]:,.2f}"
                pie = "  ·  ".join(x for x in [ultimo, c.get("origen"), pie] if x)
            css.append(f"{r}::before{{content:'{pie}';position:absolute;left:12px;bottom:4px;"
                       "font-size:.72rem;opacity:.75;white-space:nowrap}")
            valor = ahora.get(c["id"])
            nombre_c = c["nombre"]
            if c["moneda"] != "AUD" and valor and c["clase"] != "saldo":
                nombre_c += original(c, valor)
            cifra = "Sin precio" if valor is None and c["valores"] else dinero(valor or 0)
            if st.button(f"{md(nombre_c)} **{md(cifra)}**", key=k, width="stretch"):
                ficha(c)
st.markdown(f"<style>{''.join(css)}</style>", unsafe_allow_html=True)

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
