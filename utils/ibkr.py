"""Total de una cuenta IBKR mediante Flex Web Service."""
import time
import xml.etree.ElementTree as ET
import pandas as pd
import requests
import streamlit as st

BASE = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService"
# palabra del nombre de la tarjeta -> secciones posibles en los secrets
CUENTAS = {"dividendo": ["ibkr_dividendos", "ibkr-dividendos"],
           "opcion": ["ibkr_opciones", "ibkr-opciones", "ibkr"]}

def cuenta_de(nombre):
    return next((secciones for clave, secciones in CUENTAS.items() if clave in nombre.lower()), None)

def _pedir(servicio, token, q):
    try:  # el mensaje original llevaría el token en la URL: no se muestra
        r = requests.get(f"{BASE}/{servicio}", params={"t": token, "q": q, "v": "3"},
                         headers={"User-Agent": "Python/portfolio"}, timeout=30)
        r.raise_for_status()
        return ET.fromstring(r.content)
    except Exception:
        raise RuntimeError("No se pudo conectar con IBKR o la respuesta no es válida.") from None

def _error(x):
    return f"IBKR {x.findtext('ErrorCode')}: {x.findtext('ErrorMessage')}"

def total_ibkr(secciones):
    """Devuelve (total, fecha del informe, divisa o None)."""
    nombre = next((s for s in secciones if s in st.secrets), None)
    if not nombre:
        raise RuntimeError(f"Falta la sección [{secciones[0]}] en los secrets.")
    cfg = st.secrets[nombre]
    if "flex_token" not in cfg or "flex_query_id" not in cfg:
        raise RuntimeError(f"En [{nombre}] faltan flex_token o flex_query_id.")
    envio = _pedir("SendRequest", cfg["flex_token"], cfg["flex_query_id"])
    if envio.findtext("Status") != "Success":
        raise RuntimeError(_error(envio))
    for _ in range(10):
        time.sleep(3)
        informe = _pedir("GetStatement", cfg["flex_token"], envio.findtext("ReferenceCode"))
        if informe.tag == "FlexQueryResponse":
            break
        if informe.findtext("ErrorCode") != "1019":  # 1019: todavía se está generando
            raise RuntimeError(_error(informe))
    else:
        raise RuntimeError("IBKR sigue generando el informe. Prueba en unos minutos.")
    total, fechas, divisa = 0.0, [], None
    for cuenta in informe.iter("FlexStatement"):
        filas = [f for f in cuenta.iter("EquitySummaryByReportDateInBase") if f.get("total")]
        if filas:
            ultima = max(filas, key=lambda f: pd.to_datetime(f.get("reportDate")))
            total += float(ultima.get("total"))
            fechas.append(pd.to_datetime(ultima.get("reportDate")))
            divisa = ultima.get("currency") or divisa
    if not fechas:
        raise RuntimeError("El informe no trae el total (sección «Net Asset Value» de la Flex Query).")
    return total, max(fechas).date(), divisa
