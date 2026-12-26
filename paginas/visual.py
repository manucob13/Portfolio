from datetime import datetime
from html import escape
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from utils.calculo import valorar, yahoo, diario

TIPOS = {"Super": ("🏦", "#4C9BE8"), "Acciones y fondos": ("📈", "#3CB98B"),
         "Efectivo y cuentas": ("🪙", "#F0934E"), "Bonos": ("💵", "#9B7EDE")}
CLAVES = [("bono", "💵"), ("bond", "💵"), ("opcion", "🎯"), ("dividendo", "💰"), ("super", "🏦"),
          ("cash", "🪙"), ("cobas", "🌍")]

def icono(nombre, defecto="📈"):
    return next((i for k, i in CLAVES if k in nombre.lower()), defecto)

def dinero(x):
    return ("-" if x < -0.5 else "") + f"${abs(x):,.0f}"

db = st.session_state.db
if not db:
    st.info("Todavía no hay datos. Ve a la página Datos.")
    st.stop()
tabla, avisos = valorar(db)
if tabla.empty:
    st.info("Añade un valor en la página Datos.")
    st.stop()
for a in avisos:
    st.warning(a)

comps = {c["id"]: c for c in db["componentes"] if c["id"] in tabla.columns}
grupo = {i: c["grupo"] or c["tipo"] for i, c in comps.items()}
propios = {g["nombre"]: (g["icono"], g["color"]) for g in db.get("grupos", [])}
meta = {}
for i, n in grupo.items():
    ic, color = propios.get(n) or TIPOS.get(comps[i]["tipo"], ("💼", "#E3B341"))
    meta[n] = (icono(n, ic), color)
colores = {n: m[1] for n, m in meta.items()}

fecha_mod = ""
if db.get("modificado"):
    fecha_mod = "Última modificación: " + datetime.fromisoformat(db["modificado"]).strftime("%d/%m/%Y %H:%M")
st.html('<div style="text-align:center;padding:10px 28px;border-radius:14px;color:#fff;'
        'background:linear-gradient(120deg,#0B1F3A,#14507A 55%,#1F8A70)">'
        '<div style="font-size:clamp(1.5rem,3vw,2.1rem);font-weight:800;letter-spacing:.02em;line-height:1.15">'
        'Portfolio Global <span style="color:#F2C14E">KAyMA</span></div>'
        '<div style="width:60px;height:3px;background:#F2C14E;border-radius:2px;margin:6px auto"></div>'
        f'<div style="font-size:.7rem;opacity:.75;text-align:right;margin-right:-16px;margin-bottom:-4px">{fecha_mod}</div></div>')
st.html('<style>[class*="st-key-caja_"]{background:#8881;border-radius:14px;padding:12px;'
        'box-shadow:0 2px 10px #0002}</style>')
elegidos = st.pills("Grupos (sin elegir se muestran todos)", sorted(meta), selection_mode="multi",
                    format_func=lambda n: f"{meta[n][0]} {n}")
ids = [i for i in tabla.columns if not elegidos or grupo[i] in elegidos]
tabla = tabla[ids].copy()

# Saldos anotados tarde (o tras un hueco a cero): se estiman hacia atrás solo en las gráficas
with st.popover("⚙️ Corrección de saltos"):
    corregir = st.toggle("Corregir saldos anotados tarde", value=True)
    inicio = pd.Timestamp(st.date_input("Suponer que ese dinero existía desde", datetime(2025, 10, 1)))
    estimados = []
    if corregir:
        actual = tabla.iloc[-1].sum()
        for i in ids:
            if comps[i]["clase"] != "saldo":
                continue
            con = tabla[i].fillna(0) > 0.5
            altas = tabla.index[con & ~con.shift(1, fill_value=False)]
            if len(altas) and altas[-1] > inicio and tabla.at[altas[-1], i] > 0.02 * actual:
                hueco = (tabla.index >= inicio) & (tabla.index < altas[-1]) & ~con.values
                tabla.loc[hueco, i] = tabla.at[altas[-1], i]
                estimados.append(comps[i]["nombre"])
    st.caption("Estimados: " + (", ".join(estimados) or "ninguno") + ". Tus datos guardados no cambian.")
total = tabla.sum(axis=1)
hoy = total.iloc[-1]

# Cabecera
def chip(etiqueta, antes):
    if antes <= 0:
        return ""
    d = hoy - antes
    color = "#3CB98B" if d >= 0 else "#E5636B"
    return (f'<span style="background:{color}26;color:{color};border-radius:20px;padding:3px 10px;font-weight:600;font-size:.85rem">'
            f'{etiqueta}: {"+" if d >= 0 else ""}{dinero(d)} ({d / antes:+.1%})</span>')

def en(fecha):
    previo = total[:fecha]
    return previo.iloc[-1] if len(previo) else 0

fin = total.index[-1]
st.html(f'<div style="border-radius:14px;padding:8px 18px;background:linear-gradient(120deg,#4C9BE833,#3CB98B33)">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px">'
        f'<div style="display:flex;align-items:baseline;gap:14px;flex-wrap:wrap"><span>Patrimonio total AUD</span>'
        f'<span style="font-size:1.8rem;font-weight:800">{dinero(hoy)}</span></div>'
        f'<div style="display:flex;gap:10px;flex-wrap:wrap">{chip("30 días", en(fin - pd.Timedelta(days=30)))}'
        f'{chip("Este año", en(pd.Timestamp(fin.year - 1, 12, 31)))}'
        f'{chip("12 meses", en(fin - pd.DateOffset(years=1)))}</div></div></div>')
st.caption("Los cambios incluyen aportaciones y saldos nuevos, no solo rentabilidad.")

# Evolución
with st.container(border=True, key="caja_1"):
    st.subheader("Evolución del patrimonio")
    a, b, c = st.columns([3, 2, 1], vertical_alignment="bottom")
    periodo = a.segmented_control("Periodo", ["1 año", "Año en curso", "3 años", "Todo", "Elegir años"],
                                  default="1 año") or "1 año"
    modo = b.segmented_control("Vista", ["Total", "Por grupo"], default="Total")
    log = c.toggle("Escala log", value=True)
    semanal = tabla.resample("W").last()
    semanal.index = semanal.index.where(semanal.index <= fin, fin)
    if periodo == "1 año":
        semanal = semanal[semanal.index >= fin - pd.DateOffset(years=1)]
    elif periodo == "Año en curso":
        semanal = semanal[semanal.index.year == fin.year]
    elif periodo == "3 años":
        semanal = semanal[semanal.index >= fin - pd.DateOffset(years=3)]
    elif periodo == "Elegir años":
        anios = sorted(set(total[total != 0].index.year)) or [fin.year]
        if len(anios) > 1:
            desde, hasta = st.select_slider("Años", anios, (anios[-2], anios[-1]))
            semanal = semanal[(semanal.index.year >= desde) & (semanal.index.year <= hasta)]
    fig = go.Figure()
    if modo == "Por grupo":
        por = semanal.T.groupby(pd.Series(grupo)[ids]).sum().T
        for n in por.iloc[-1].sort_values(ascending=False).index:
            fig.add_scatter(x=por.index, y=por[n].where(por[n] > 0) if log else por[n], name=f"{meta[n][0]} {n}",
                            line=dict(color=colores[n], width=2), stackgroup=None if log else "uno")
    else:
        serie_total = semanal.sum(axis=1)
        fig.add_scatter(x=serie_total.index, y=serie_total.where(serie_total > 0), name="Total",
                        line=dict(color="#4C9BE8", width=3), fill=None if log else "tozeroy")
    fig.update_layout(height=290, hovermode="x unified", margin=dict(t=10, b=10),
                      legend=dict(orientation="h", y=1.1))
    fig.update_yaxes(type="log" if log else "linear", tickprefix="$", tickformat=",.0f", hoverformat=",.0f")
    st.plotly_chart(fig)

# Reparto y cierre de año
valores = tabla.iloc[-1].fillna(0).clip(lower=0)
vivos = [i for i in ids if comps[i]["activo"] and valores[i] > 0.5]
suma = {}
for i in vivos:
    suma[grupo[i]] = suma.get(grupo[i], 0) + valores[i]
a, b = st.columns(2)
a, b = a.container(border=True, key="caja_2", height="stretch"), b.container(border=True, key="caja_3", height="stretch")
a.subheader("Por grupo")
if vivos:
    orden = sorted(suma, key=suma.get, reverse=True)
    queso = go.Figure(go.Pie(labels=[f"{meta[n][0]} {n}" for n in orden], values=[suma[n] for n in orden],
                             marker_colors=[colores[n] for n in orden], hole=0.6, sort=False,
                             texttemplate="%{percent:.0%}", textposition="outside",
                             hovertemplate="%{label}: $%{value:,.0f}<extra></extra>"))
    queso.update_layout(height=260, margin=dict(t=30, b=10), legend=dict(orientation="h", font_size=15))
    a.plotly_chart(queso)
b.subheader("Cierre de cada año")
cierre = total.resample("YE").last()
barras = go.Figure(go.Bar(x=cierre.index.year.astype(str), y=cierre.values, marker_color="#4C9BE8",
                          text=[f"${x / 1000:,.0f}k" for x in cierre], textposition="outside"))
barras.update_layout(height=260, margin=dict(t=25, b=5))
barras.update_yaxes(tickprefix="$", tickformat=",.0f")
b.plotly_chart(barras)

# Incremento del patrimonio por año
with st.container(border=True, key="caja_4"):
    st.subheader("Incremento del patrimonio por año")
    subidas = cierre.diff()
    tope = subidas.abs().max()
    tope = tope if pd.notna(tope) and tope > 0 else 1
    filas = ""
    for fecha, valor in cierre.items():
        d = subidas[fecha]
        anio = f"{fecha.year} (hasta hoy)" if fecha.year == fin.year else str(fecha.year)
        if pd.isna(d):
            texto, color, ancho = "Primer año", "#8884", 0
        else:
            color = "#3CB98B" if d >= 0 else "#E5636B"
            previo = valor - d
            texto = ("+" if d >= 0 else "") + dinero(d) + (f" ({d / previo:+.0%})" if previo > 0 else "")
            ancho = abs(d) / tope * 100
        filas = (f'<div style="margin:6px 0"><div style="display:flex;justify-content:space-between;gap:12px">'
                 f'<b>{anio}</b><span><b style="color:{color}">{texto}</b>'
                 f'<span style="opacity:.6;margin-left:14px">cierre {dinero(valor)}</span></span></div>'
                 f'<div style="background:#8882;border-radius:6px;height:12px;margin-top:2px">'
                 f'<div style="width:{ancho:.1f}%;min-width:{4 if ancho else 0}px;background:{color};'
                 f'height:12px;border-radius:6px"></div></div></div>') + filas
    st.html(filas)
    st.caption("Incluye aportaciones y, si la corrección de saltos está activa, saldos estimados.")

# Ranking de componentes
if vivos:
    with st.container(border=True, key="caja_5"):
        st.subheader("Cada componente")
        de_menor = sorted(vivos, key=lambda i: valores[i])
        rank = go.Figure(go.Bar(
            orientation="h", x=[valores[i] for i in de_menor],
            y=[f"{icono(comps[i]['nombre'], meta[grupo[i]][0])} {comps[i]['nombre']}" for i in de_menor],
            marker_color=[colores[grupo[i]] for i in de_menor], text=[dinero(valores[i]) for i in de_menor],
            textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{text}<extra></extra>"))
        rank.update_layout(height=30 + 27 * len(de_menor), margin=dict(t=5, b=5, r=90))
        rank.update_xaxes(visible=False)
        rank.update_yaxes(tickfont_size=15)
        st.plotly_chart(rank)

# Divisas y movimientos
a, b = st.columns([2, 3])
a, b = a.container(border=True, key="caja_6", height="stretch"), b.container(border=True, key="caja_7", height="stretch")
if vivos:
    divisa = valores[vivos].groupby([comps[i]["moneda"] for i in vivos]).sum()
    a.subheader("Exposición por divisa")
    queso = px.pie(names=divisa.index, values=divisa.values, hole=0.6)
    queso.update_traces(textinfo="label+percent", hovertemplate="%{label}: $%{value:,.0f}<extra></extra>")
    queso.update_layout(height=300, showlegend=False, margin=dict(t=10, b=10))
    a.plotly_chart(queso)

dias = {"30 días": 30, "3 meses": 91, "6 meses": 182, "12 meses": 365}
with b.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    st.subheader("Qué ha subido y qué ha bajado", anchor=False, width="content")
    plazo = st.segmented_control("Plazo", list(dias), default="12 meses", label_visibility="collapsed",
                                 width="content") or "12 meses"
previo = tabla[:fin - pd.Timedelta(days=dias[plazo])]
if len(previo):
    cambio = (tabla.iloc[-1].fillna(0) - previo.iloc[-1].fillna(0))
    cambio = cambio[cambio.abs() >= 1].sort_values()
    if cambio.empty:
        b.info("Sin cambios en este plazo.")
    else:
        mov = go.Figure(go.Bar(
            orientation="h", x=cambio.values, y=[comps[i]["nombre"] for i in cambio.index],
            marker_color=["#3CB98B" if x >= 0 else "#E5636B" for x in cambio],
            text=[("+" if x >= 0 else "") + dinero(x) for x in cambio], textposition="auto",
            insidetextfont=dict(color="#FFFFFF", size=15), outsidetextfont=dict(size=14),
            textangle=0, constraintext="none",
            hovertemplate="%{y}: %{text}<extra></extra>"))
        mov.update_layout(height=290, margin=dict(t=5, b=5))
        mov.update_xaxes(tickprefix="$", tickformat=",.0f")
        b.plotly_chart(mov)
    b.caption("En AUD. Incluye aportaciones, traspasos y tipo de cambio.")
