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

st.title("Portfolio familiar")
if db.get("modificado"):
    st.caption("Última modificación: " + datetime.fromisoformat(db["modificado"]).strftime("%d/%m/%Y %H:%M"))
elegidos = st.pills("Grupos (sin elegir se muestran todos)", sorted(meta), selection_mode="multi",
                    format_func=lambda n: f"{meta[n][0]} {n}")
ids = [i for i in tabla.columns if not elegidos or grupo[i] in elegidos]
tabla = tabla[ids]
total = tabla.sum(axis=1)
hoy = total.iloc[-1]

# Cabecera
def chip(etiqueta, antes):
    if antes <= 0:
        return ""
    d = hoy - antes
    color = "#3CB98B" if d >= 0 else "#E5636B"
    return (f'<span style="background:{color}26;color:{color};border-radius:20px;padding:6px 14px;font-weight:600">'
            f'{etiqueta}: {"+" if d >= 0 else ""}{dinero(d)} ({d / antes:+.1%})</span>')

def en(fecha):
    previo = total[:fecha]
    return previo.iloc[-1] if len(previo) else 0

fin = total.index[-1]
st.html(f'<div style="border-radius:18px;padding:24px;background:linear-gradient(120deg,#4C9BE833,#3CB98B33)">'
        f'<div>Patrimonio total (AUD)</div><div style="font-size:3.4rem;font-weight:800">{dinero(hoy)}</div>'
        f'<div style="display:flex;gap:10px;flex-wrap:wrap">{chip("30 días", en(fin - pd.Timedelta(days=30)))}'
        f'{chip("Este año", en(pd.Timestamp(fin.year - 1, 12, 31)))}'
        f'{chip("12 meses", en(fin - pd.DateOffset(years=1)))}</div></div>')
st.caption("Los cambios incluyen aportaciones y saldos nuevos, no solo rentabilidad.")

# Evolución
st.subheader("Evolución del patrimonio")
a, b, c = st.columns([3, 2, 1], vertical_alignment="bottom")
anios = sorted(set(total[total != 0].index.year)) or [fin.year]
desde, hasta = a.select_slider("Años", anios, (anios[0], anios[-1])) if len(anios) > 1 else (anios[0], anios[0])
modo = b.segmented_control("Vista", ["Total", "Por grupo"], default="Total")
log = c.toggle("Escala log")
semanal = tabla.resample("W").last()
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
fig.update_layout(height=460, hovermode="x unified", margin=dict(t=10, b=10),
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
a.subheader("Dónde está el dinero")
if vivos:
    sol = go.Figure(go.Sunburst(
        ids=[f"g:{n}" for n in suma] + vivos,
        labels=[f"{meta[n][0]} {n}" for n in suma] + [comps[i]["nombre"] for i in vivos],
        parents=[""] * len(suma) + [f"g:{grupo[i]}" for i in vivos],
        values=list(suma.values()) + [valores[i] for i in vivos], branchvalues="total",
        marker_colors=[colores[n] for n in suma] + [colores[grupo[i]] for i in vivos],
        texttemplate="%{label}<br>%{percentRoot:.0%}", hovertemplate="%{label}<br>$%{value:,.0f}<extra></extra>"))
    sol.update_layout(height=440, margin=dict(t=5, b=5, l=5, r=5))
    a.plotly_chart(sol)
b.subheader("Cierre de cada año")
cierre = total.resample("YE").last()
barras = go.Figure(go.Bar(x=cierre.index.year.astype(str), y=cierre.values, marker_color="#4C9BE8",
                          text=[f"${x / 1000:,.0f}k" for x in cierre], textposition="outside"))
barras.update_layout(height=440, margin=dict(t=25, b=5))
barras.update_yaxes(tickprefix="$", tickformat=",.0f")
b.plotly_chart(barras)

# Tarjetas por grupo, con la tendencia de 12 meses
def linea(s, color):
    s = s.fillna(0).resample("W").last().tail(52)
    if len(s) < 2:
        return ""
    bajo, rango = s.min(), (s.max() - s.min()) or 1
    puntos = " ".join(f"{k * 200 / (len(s) - 1):.0f},{36 - (x - bajo) / rango * 32:.0f}" for k, x in enumerate(s))
    return (f'<svg viewBox="0 0 200 40" width="100%" height="40" preserveAspectRatio="none">'
            f'<polyline points="{puntos}" fill="none" stroke="{color}" stroke-width="2"/></svg>')

total_vivo = sum(suma.values()) or 1
for n in sorted(suma, key=suma.get, reverse=True):
    ic, color = meta[n]
    tarjetas = "".join(
        f'<div style="border:1px solid {color}66;border-radius:14px;padding:14px;background:{color}14">'
        f'<div style="font-size:1.8rem">{icono(comps[i]["nombre"], ic)}</div>'
        f'<div style="opacity:.75">{escape(comps[i]["nombre"])}</div>'
        f'<div style="font-size:1.5rem;font-weight:800">{dinero(valores[i])}</div>'
        f'<div style="font-size:.75rem;opacity:.6">{valores[i] / total_vivo:.1%} del total</div>'
        f'{linea(tabla[i], color)}</div>'
        for i in sorted([i for i in vivos if grupo[i] == n], key=lambda i: -valores[i]))
    st.html(f'<h3 style="border-bottom:4px solid {color};padding-bottom:6px">{ic} {escape(n)}'
            f'<span style="float:right">{dinero(suma[n])}</span></h3>'
            f'<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px">'
            f'{tarjetas}</div>')

# Divisas e ingresos
a, b = st.columns(2)
if vivos:
    divisa = valores[vivos].groupby([comps[i]["moneda"] for i in vivos]).sum()
    queso = px.pie(names=divisa.index, values=divisa.values, hole=0.6, title="Exposición por divisa")
    queso.update_traces(textinfo="label+percent", hovertemplate="%{label}: $%{value:,.0f}<extra></extra>")
    a.plotly_chart(queso)
filas = []
for f in db["flujos"]:
    if f["id"] in ids:
        moneda, dia = comps[f["id"]]["moneda"], pd.Timestamp(f["fecha"])
        cambio = 1.0
        if moneda != "AUD":
            tasas = yahoo(f"{moneda}AUD=X", tabla.index[0])
            cambio = diario(tasas, pd.DatetimeIndex([dia])).iloc[0] if len(tasas) else None
        if cambio and pd.notna(cambio):
            filas.append({"año": str(dia.year), "AUD": f["importe"] * cambio,
                          "tipo": "Dividendos" if f["tipo"] == "DIVIDENDS" else "Intereses"})
if filas:
    ing = pd.DataFrame(filas).groupby(["año", "tipo"], as_index=False)["AUD"].sum()
    barras = px.bar(ing, x="año", y="AUD", color="tipo", title="Dividendos e intereses (AUD)")
    barras.update_yaxes(tickprefix="$", tickformat=",.0f")
    b.plotly_chart(barras)
