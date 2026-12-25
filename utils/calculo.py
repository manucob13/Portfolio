import pandas as pd
import streamlit as st
import yfinance as yf

@st.cache_data(ttl=3600, show_spinner="Consultando precios...")
def yahoo(ticker, desde):
    try:
        s = yf.download(ticker, start=desde, auto_adjust=False, progress=False,
                        multi_level_index=False)["Close"].dropna()
        s.index = pd.to_datetime(s.index).tz_localize(None)
        return s
    except Exception:
        return pd.Series(dtype=float)

def serie(d):
    s = pd.Series(d, dtype=float)
    s.index = pd.to_datetime(s.index)
    return s.sort_index()

def diario(s, dias):
    return s.reindex(s.index.union(dias)).ffill().reindex(dias)

def valorar(db):
    """Valor diario en AUD de cada componente, y lista de avisos."""
    comps = [c for c in db["componentes"] if c["valores"]]
    if not comps:
        return pd.DataFrame(), []
    inicio = min(min(c["valores"]) for c in comps)
    dias = pd.date_range(inicio, pd.Timestamp.today().normalize())
    tabla, avisos = {}, []
    for c in comps:
        v = diario(serie(c["valores"]), dias).fillna(0)
        if c["clase"] == "valor":
            p = serie(c["precios"])
            if c["ticker"] and v.iloc[-1] != 0:
                nuevos = yahoo(c["ticker"], inicio)
                if nuevos.empty:
                    avisos.append(f"Sin precio actual de Yahoo para {c['nombre']}; uso el último guardado.")
                p = nuevos.combine_first(p)
            p = diario(p, dias)
            if v.iloc[-1] != 0 and pd.isna(p.iloc[-1]):
                avisos.append(f"{c['nombre']} no tiene precio y no está en el total.")
            v = (v * p).where(v != 0, 0)
        if c["moneda"] != "AUD":
            fx = diario(yahoo(f"{c['moneda']}AUD=X", inicio), dias).bfill()
            if fx.isna().all():
                avisos.append(f"Sin cambio {c['moneda']}/AUD: {c['nombre']} no está en el total.")
            v = (v * fx).where(v != 0, 0)
        tabla[c["id"]] = v
    return pd.DataFrame(tabla), avisos
