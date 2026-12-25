import xml.etree.ElementTree as ET
from datetime import date

SUMAN = {"DEPOSIT", "TRANSFER_IN", "SELL", "INTEREST", "DIVIDENDS", "FEES_REFUND", "TAX_REFUND"}
ENTRAN = {"BUY", "DELIVERY_INBOUND", "TRANSFER_IN"}

def importar(contenido):
    raiz = ET.fromstring(contenido)
    padres = {h: p for p in raiz.iter() for h in p}

    def resolver(e):
        while e.get("reference") is not None:
            for parte in e.get("reference").split("/"):
                if parte == "..":
                    e = padres[e]
                else:
                    nombre, _, i = parte.partition("[")
                    e = e.findall(nombre)[int(i[:-1]) - 1 if i else 0]
        return e

    comps, flujos, unidades = [], [], {}

    def nuevo(e, nombre, moneda, tipo, clase, ticker=""):
        n = nombre.lower()
        persona = "Manuel" if "manuel" in n else "Katherine" if "kather" in n else "Sin asignar"
        c = {"id": e.findtext("uuid"), "nombre": nombre.strip(), "persona": persona,
             "tipo": tipo, "grupo": "", "moneda": moneda, "ticker": ticker,
             "activo": True, "clase": clase, "valores": {}, "precios": {}}
        comps.append(c)
        return c

    cuentas = [e for e in raiz.iter() if e.find("transactions") is not None
               and e.find("name") is not None and e.findtext("uuid")]
    for cuenta in cuentas:
        movs = sorted((resolver(t) for t in cuenta.find("transactions")),
                      key=lambda t: t.findtext("date"))
        moneda = cuenta.findtext("currencyCode")
        if moneda:
            n = cuenta.findtext("name").lower()
            tipo = "Super" if "super" in n else "Bonos" if "bond" in n else "Efectivo y cuentas"
            c = nuevo(cuenta, cuenta.findtext("name"), moneda, tipo, "saldo")
            saldo = 0
            for t in movs:
                clase, fecha = t.findtext("type"), t.findtext("date")[:10]
                importe = int(t.findtext("amount")) / 100
                saldo += importe if clase in SUMAN else -importe
                c["valores"][fecha] = round(saldo, 2)
                if clase in ("DIVIDENDS", "INTEREST"):
                    flujos.append({"id": c["id"], "fecha": fecha, "tipo": clase, "importe": importe})
        else:
            for t in movs:
                valor, clase = t.find("security"), t.findtext("type")
                if valor is None:
                    continue
                signo = 1 if clase in ENTRAN else -1
                unidades.setdefault(resolver(valor).findtext("uuid"), []).append(
                    (t.findtext("date")[:10], signo * int(t.findtext("shares")) / 1e8))

    for s in raiz.findall("./securities/security"):
        movs = unidades.get(s.findtext("uuid"))
        if not movs:
            continue
        c = nuevo(s, s.findtext("name"), s.findtext("currencyCode"), "Acciones y fondos",
                  "valor", s.findtext("tickerSymbol") or "")
        total = 0
        for fecha, q in sorted(movs):
            total += q
            c["valores"][fecha] = round(total, 6)
        for p in s.findall("./prices/price"):  # último precio de cada semana
            semana = "%d-%02d" % date.fromisoformat(p.get("t")).isocalendar()[:2]
            c["precios"][semana] = (p.get("t"), int(p.get("v")) / 1e8)
        c["precios"] = dict(c["precios"].values())
    return {"componentes": comps, "flujos": flujos}
