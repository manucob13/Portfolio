import pandas as pd
import plotly.express as px
import streamlit as st
from utils.calculo import valorar

st.title("Portfolio familiar")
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

info = pd.DataFrame(db["componentes"]).set_index("id").loc[tabla.columns]
info["grupo"] = info["grupo"].fillna("").replace("", "Sin grupo")
for col, nombre in zip(st.columns(3), ["persona", "tipo", "grupo"]):
    sel = col.multiselect(f"Filtrar por {nombre}", sorted(info[nombre].unique()))
    if sel:
        info = info[info[nombre].isin(sel)]
if info.empty:
    st.info("Ningún componente coincide con los filtros.")
    st.stop()
tabla = tabla[info.index]
a, b = st.columns(2)
por = a.radio("Agrupar por", ["tipo", "persona", "grupo", "nombre", "moneda"], horizontal=True)
periodo = b.radio("Periodo", ["3 meses", "1 año", "3 años", "Todo"], index=3, horizontal=True)

total = tabla.sum(axis=1)
m = st.columns(3)
m[0].metric("Valor total (AUD)", f"{total.iloc[-1]:,.0f}")
for col, etiqueta, n in [(m[1], "Cambio en 30 días", 30), (m[2], "Cambio en 1 año", 365)]:
    if len(total) > n:
        col.metric(etiqueta, f"{total.iloc[-1] - total.iloc[-1 - n]:+,.0f}")
st.caption("Los cambios incluyen aportaciones, retiradas y saldos recién registrados, no solo rentabilidad.")

actual = info.assign(valor=tabla.iloc[-1])
actual = actual[actual["activo"] & (actual["valor"] > 0.5)]
meses = {"3 meses": 3, "1 año": 12, "3 años": 36}.get(periodo)
vista = tabla[tabla.index >= tabla.index[-1] - pd.DateOffset(months=meses)] if meses else tabla

a, b = st.columns(2)
a.plotly_chart(px.pie(actual, names=por, values="valor", hole=0.55, title="Reparto actual"))
b.plotly_chart(px.treemap(actual, path=[px.Constant("Familia"), "persona", "tipo", "nombre"],
                          values="valor", title="Mapa del patrimonio"))
st.plotly_chart(px.line(x=vista.index, y=vista.sum(axis=1), title="Evolución del total",
                        labels={"x": "", "y": "AUD"}))
grupos = vista.T.groupby(info[por]).sum().T.resample("W").last()
st.plotly_chart(px.area(grupos, title=f"Evolución por {por}",
                        labels={"value": "AUD", "index": "", "variable": por}))

a, b = st.columns(2)
a.plotly_chart(px.bar(actual.groupby("moneda", as_index=False)["valor"].sum(),
                      x="moneda", y="valor", title="Exposición por divisa (en AUD)"))
f = pd.DataFrame(db["flujos"])
if not f.empty:
    f = f[f["id"].isin(info.index)].copy()
    f["año"], f["moneda"] = f["fecha"].str[:4], f["id"].map(info["moneda"])
    if not f.empty:
        ing = f.groupby(["año", "moneda", "tipo"], as_index=False)["importe"].sum()
        b.plotly_chart(px.bar(ing, x="año", y="importe", color="tipo", facet_row="moneda",
                              title="Dividendos e intereses (moneda original)"))

st.dataframe(actual[["nombre", "persona", "tipo", "grupo", "valor"]].sort_values("valor", ascending=False),
             hide_index=True, column_config={"valor": st.column_config.NumberColumn("Valor AUD", format="%.0f")})
