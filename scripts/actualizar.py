#!/usr/bin/env python3
"""Actualiza los datos de Congreso a la Vista.

Lee los datos abiertos de la Cámara de Diputadas y Diputados y del Senado,
y guarda archivos JSON en la carpeta data/. No necesita instalar nada:
usa solo la biblioteca estándar de Python 3.9 o superior.

Uso:
    python3 scripts/actualizar.py

Reglas:
- Si una fuente falla, se conservan los datos anteriores de esa fuente.
- Cada votación se marca como verificada solo si los votos por persona
  suman exactamente los totales oficiales.
- Nunca se reordena data/personas.json: las personas nuevas se agregan al
  final y las que dejan el cargo quedan marcadas con "activo": false.
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(RAIZ, "data")
INICIO_PERIODO = "2026-03-11"
CAMARA = "https://opendata.camara.cl/camaradiputados/WServices"
SENADO = "https://tramitacion.senado.cl/wspublico"
AGENTE = "CongresoALaVista/1.0 (proyecto ciudadano; datos abiertos)"
PAUSA = float(os.environ.get("PAUSA", "0.4"))
MAX_DETALLES = int(os.environ.get("MAX_DETALLES", "4000"))
MAX_BOLETINES = int(os.environ.get("MAX_BOLETINES", "600"))
MAX_PROYECTOS = int(os.environ.get("MAX_PROYECTOS", "1500"))
MAX_SESIONES = int(os.environ.get("MAX_SESIONES", "400"))

# Nombres oficiales de partidos -> código de la app. Se usa primero el nombre completo,
# porque algunas siglas se repiten entre partidos distintos.
NOMBRES = {
    "partido republicano": "REP", "partido republicano de chile": "REP",
    "partido nacional libertario": "PNL", "partido social cristiano": "PSC",
    "union democrata independiente": "UDI", "renovacion nacional": "RN",
    "evopoli": "EVO", "evolucion politica": "EVO", "democratas": "DEM", "partido democratas": "DEM",
    "partido democratas chile": "DEM", "partido accion humanista": "AH", "accion humanista": "AH",
    "partido de la gente": "PDG", "partido socialista": "PS", "partido socialista de chile": "PS",
    "partido por la democracia": "PPD", "partido liberal": "PL", "partido liberal de chile": "PL",
    "partido radical": "PR", "partido radical de chile": "PR", "partido radical socialdemocrata": "PR",
    "democracia cristiana": "DC", "partido democrata cristiano": "DC", "frente amplio": "FA",
    "partido comunista": "PC", "partido comunista de chile": "PC",
    "federacion regionalista verde social": "FRVS", "accion humanista": "AH",
    "independiente": "IND", "independientes": "IND",
}
# Siglas: solo se usan si no viene el nombre.
SIGLAS = {
    "prep": "REP", "rep": "REP", "pnl": "PNL", "psc": "PSC", "udi": "UDI", "rn": "RN",
    "evop": "EVO", "dem": "DEM", "pdg": "PDG", "ps": "PS", "ppd": "PPD", "pl": "PL", "pr": "PR",
    "pdc": "DC", "dc": "DC", "fa": "FA", "pcch": "PC", "frvs": "FRVS", "pah": "AH", "ind": "IND",
}
REGIONES = {
    "arica": "arica", "tarapaca": "tarapaca", "antofagasta": "antofagasta", "atacama": "atacama",
    "coquimbo": "coquimbo", "valparaiso": "valparaiso", "metropolitana": "metropolitana",
    "higgins": "ohiggins", "maule": "maule", "nuble": "nuble", "biobio": "biobio", "bio bio": "biobio",
    "araucania": "araucania", "los rios": "losrios", "los lagos": "loslagos", "aysen": "aysen",
    "magallanes": "magallanes",
}


# ---------- utilidades ----------

def sin_tildes(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def palabras(s):
    return re.sub(r"[^a-z ]", " ", sin_tildes(s).lower().replace("-", " ")).split()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes(s).lower()).strip("-")


def descargar(url, intentos=3):
    error = None
    for i in range(intentos):
        try:
            pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
            with urllib.request.urlopen(pedido, timeout=90) as r:
                return r.read()
        except Exception as e:  # red caída, servidor lento, etc.
            error = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"No se pudo descargar {url}: {error}")


def leer_xml(contenido):
    raiz = ET.fromstring(contenido)
    for el in raiz.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return raiz


def hijo(el, *nombres):
    if el is None:
        return None
    buscados = {n.lower() for n in nombres}
    for c in el:
        if isinstance(c.tag, str) and c.tag.lower() in buscados:
            return c
    return None


def texto(el, *nombres):
    c = hijo(el, *nombres)
    return (c.text or "").strip() if c is not None else ""


def todos(raiz, nombre):
    if raiz is None:
        return []
    n = nombre.lower()
    return [e for e in raiz.iter() if isinstance(e.tag, str) and e.tag.lower() == n]


def fecha_iso(s):
    s = (s or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    m = re.match(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return ""


def entero(s):
    try:
        return int(str(s).strip())
    except (TypeError, ValueError):
        return None


def codigo_partido(nombre, alias=""):
    k = " ".join(palabras(nombre))
    if k in NOMBRES:
        return NOMBRES[k]
    if nombre and nombre.strip():
        return nombre.strip()  # partido nuevo: se muestra su nombre oficial
    return SIGLAS.get(" ".join(palabras(alias)), (alias or "").strip() or "IND")


def opcion(txt):
    t = " ".join(palabras(txt))
    if not t:
        return None
    if "afirm" in t or t in ("si", "a favor", "favor"):
        return "F"
    if "contra" in t or "negat" in t or t == "no":
        return "C"
    if "absten" in t:
        return "A"
    if "dispens" in t:
        return "D"
    if "pareo" in t:
        return "P"
    return None


def emparejar(nombre, candidatos):
    """Devuelve el índice de la persona que calza con el nombre, o None."""
    if "," in nombre:  # "Araya Guerrero, Pedro" -> "Pedro Araya Guerrero"
        a, b = nombre.split(",", 1)
        nombre = f"{b} {a}"
    t = palabras(nombre)
    if not t:
        return None
    mejor, puntaje = [], 0
    for i, p in candidatos:
        pt = palabras(p["nombre"])
        comunes = set(t) & set(pt)
        apellidos = comunes - {pt[0], t[0]}
        if len(comunes) < 2 or not apellidos:  # exige al menos un apellido en común
            continue
        s = len(comunes) + (0.5 if pt[0] == t[0] else 0)
        if s > puntaje:
            mejor, puntaje = [i], s
        elif s == puntaje:
            mejor.append(i)
    return mejor[0] if len(mejor) == 1 else None


def cargar(nombre, defecto):
    ruta = os.path.join(DATA, nombre)
    if not os.path.exists(ruta):
        return defecto
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def guardar(nombre, datos):
    ruta = os.path.join(DATA, nombre)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, ruta)


def en_cargo(p, fecha):
    return (p.get("desde") or "0000") <= fecha and (not p.get("hasta") or fecha <= p["hasta"])


# ---------- personas ----------

def actualizar_diputados(personas):
    raiz = leer_xml(descargar(f"{CAMARA}/WSDiputado.asmx/retornarDiputadosPeriodoActual"))
    lista = todos(raiz, "DiputadoPeriodo")
    if len(lista) < 100:
        raise RuntimeError(f"La Cámara devolvió solo {len(lista)} diputados; no se actualiza la lista")
    hoy = date.today().isoformat()
    candidatos = [(i, p) for i, p in enumerate(personas) if p["cam"] == "d"]
    vistos, nuevos, cambios, saltados = set(), 0, 0, 0
    for dp in lista:
        d = hijo(dp, "Diputado")
        did = texto(d, "Id")
        nombre = " ".join(x for x in (texto(d, "Nombre"), texto(d, "ApellidoPaterno"), texto(d, "ApellidoMaterno")) if x)
        if d is None or not (did and nombre):
            saltados += 1  # fila incompleta: no se toca a nadie por ella
            if saltados > 20:
                raise RuntimeError("La lista de la Cámara llegó incompleta; no se actualiza")
            continue
        distrito = entero(texto(hijo(dp, "Distrito"), "Numero"))
        desde, hasta = fecha_iso(texto(dp, "FechaInicio")), fecha_iso(texto(dp, "FechaTermino"))
        if desde > hoy:
            desde = ""  # a veces llega una fecha futura (fin del período); no sirve como inicio
        partido, partido_oficial = partido_actual(d)
        i = next((i for i, p in candidatos if p.get("did") == did), None) if did else None
        if i is None:
            i = emparejar(nombre, candidatos)
        if i is None:
            p = {"id": slug(nombre), "cam": "d", "nombre": nombre, "partido": partido or "IND",
                 "distrito": distrito, "per": "2026–2030", "desde": desde or INICIO_PERIODO}
            if any(x["id"] == p["id"] for x in personas):
                p["id"] += "-" + (did or str(len(personas)))
            personas.append(p)
            i = len(personas) - 1
            candidatos.append((i, p))
            nuevos += 1
        p = personas[i]
        p["did"] = did
        if partido_oficial:
            p["partido_oficial"] = partido_oficial
        if distrito:
            p["distrito"] = distrito
        if p.get("desde", "") > hoy:
            p["desde"] = INICIO_PERIODO
        if desde and desde > p.get("desde", ""):
            p["desde"] = desde
        if hasta and hasta < hoy:
            p["hasta"], p["activo"] = hasta, False
        else:
            p.pop("activo", None)
        if partido and not (partido == "IND" and p["partido"].startswith("IND")) and partido != p["partido"]:
            p["partido"], cambios = partido, cambios + 1
        vistos.add(i)
    for i, p in candidatos:
        if i not in vistos and p.get("activo", True):
            p["activo"] = False
    aviso = f", {saltados} filas incompletas" if saltados else ""
    return f"{len(lista)} diputados, {nuevos} nuevos, {cambios} cambios de partido{aviso}"


def partido_actual(d):
    mejor, oficial, inicio = None, "", ""
    for m in todos(d, "Militancia"):
        ini, fin = fecha_iso(texto(m, "FechaInicio")), fecha_iso(texto(m, "FechaTermino"))
        if fin and fin < date.today().isoformat():
            continue
        if ini >= inicio:
            pt = hijo(m, "Partido")
            mejor, inicio = codigo_partido(texto(pt, "Nombre"), texto(pt, "Alias")), ini
            oficial = " ".join(x for x in (texto(pt, "Nombre"), f"({texto(pt, 'Alias')})" if texto(pt, "Alias") else "") if x)
    return mejor, oficial


def actualizar_senadores(personas):
    raiz = leer_xml(descargar(f"{SENADO}/senadores_vigentes.php"))
    lista = todos(raiz, "senador")
    if len(lista) < 40:
        raise RuntimeError(f"El Senado devolvió solo {len(lista)} senadores; no se actualiza la lista")
    candidatos = [(i, p) for i, p in enumerate(personas) if p["cam"] == "s"]
    vistos, nuevos = set(), 0
    for s in lista:
        sid = texto(s, "PARLID")
        nombre = " ".join(x for x in (texto(s, "PARLNOMBRE"), texto(s, "PARLAPELLIDOPATERNO"), texto(s, "PARLAPELLIDOMATERNO")) if x)
        i = next((i for i, p in candidatos if p.get("sid") == sid), None) if sid else None
        if i is None:
            i = emparejar(nombre, candidatos)
        if i is None:
            reg = " ".join(palabras(texto(s, "REGION")))
            region = next((v for k, v in REGIONES.items() if k in reg), None)
            p = {"id": slug(nombre), "cam": "s", "nombre": nombre, "partido": codigo_partido(texto(s, "PARTIDO")),
                 "region": region, "per": "", "desde": date.today().isoformat()}
            personas.append(p)
            i = len(personas) - 1
            candidatos.append((i, p))
            nuevos += 1
        personas[i]["sid"] = sid
        personas[i].pop("activo", None)
        vistos.add(i)
    for i, p in candidatos:
        if i not in vistos and p.get("activo", True):
            p["activo"], p["hasta"] = False, date.today().isoformat()
    return f"{len(lista)} senadores, {nuevos} nuevos"


# ---------- votaciones ----------

def votos_previos(nombre):
    """Lee un archivo de votaciones y devuelve {id: votación con 'mapa' persona->voto}."""
    previo = cargar(nombre, {"orden": [], "votaciones": []})
    orden = previo.get("orden", [])
    res = {}
    for v in previo.get("votaciones", []):
        v = dict(v)
        v["mapa"] = {pid: c for pid, c in zip(orden, v.pop("v", "")) if c != "-"}
        res[str(v["id"])] = v
    return res


def escribir_votaciones(nombre, personas, cam, votaciones):
    orden = [p["id"] for p in personas if p["cam"] == cam]
    salida = []
    for v in sorted(votaciones.values(), key=lambda x: (x.get("fecha", ""), str(x["id"])), reverse=True):
        v = dict(v)
        mapa = v.pop("mapa")
        v["v"] = "".join(mapa.get(pid, "-") for pid in orden)
        salida.append(v)
    guardar(nombre, {"orden": orden, "votaciones": salida})


def actualizar_votaciones_camara(personas):
    previas = votos_previos("votaciones-camara.json")
    lista = []
    for anno in range(int(INICIO_PERIODO[:4]), date.today().year + 1):
        raiz = leer_xml(descargar(f"{CAMARA}/WSLegislativo.asmx/retornarVotacionesXAnno?prmAnno={anno}"))
        lista += todos(raiz, "Votacion")
    por_did = {p["did"]: p for p in personas if p["cam"] == "d" and p.get("did")}
    nuevas, sin_calce, revisar, fallas = 0, set(), 0, 0
    for v in lista:
        vid = texto(v, "Id")
        fecha = fecha_iso(texto(v, "Fecha"))
        if not vid or fecha < INICIO_PERIODO:
            continue
        if vid in previas and previas[vid].get("ok"):
            continue
        if nuevas >= MAX_DETALLES:
            print(f"  Se alcanzó el tope de {MAX_DETALLES} detalles por ejecución. El resto queda para mañana.")
            break
        try:
            det = leer_xml(descargar(f"{CAMARA}/WSLegislativo.asmx/retornarVotacionDetalle?prmVotacionID={vid}", intentos=2))
        except Exception as e:
            fallas += 1
            if fallas >= 25 and nuevas == 0:
                raise RuntimeError(f"La Cámara no entregó el detalle de ninguna votación: {e}")
            continue  # se intenta de nuevo mañana
        finally:
            time.sleep(PAUSA)
        raiz_v = det if det.tag.lower() == "votacion" else (todos(det, "Votacion") or [det])[0]
        mapa = {}
        for voto in todos(raiz_v, "Voto"):
            d = hijo(voto, "Diputado")
            did = texto(d, "Id")
            op = hijo(voto, "OpcionVoto", "Opcion")
            c = opcion(op.text if op is not None else "")
            p = por_did.get(did)
            if p is None:
                sin_calce.add(did)
                continue
            mapa[p["id"]] = c or "N"
        for pareo in todos(raiz_v, "Pareo"):
            for d in todos(pareo, "Diputado"):
                p = por_did.get(texto(d, "Id"))
                if p and p["id"] not in mapa:
                    mapa[p["id"]] = "P"
        for p in personas:
            if p["cam"] == "d" and p["id"] not in mapa and en_cargo(p, fecha):
                mapa[p["id"]] = "N"
        tot = [entero(texto(raiz_v, k)) or entero(texto(v, k)) or 0 for k in ("TotalSi", "TotalNo", "TotalAbstencion", "TotalDispensado")]
        cuenta = [sum(1 for c in mapa.values() if c == k) for k in "FCAD"]
        desc = texto(raiz_v, "Descripcion") or texto(v, "Descripcion")
        boletin = texto(raiz_v, "Boletin")
        for fuente in (desc, texto(v, "Descripcion")):
            m = re.search(r"\b(\d{4,5}-\d{2})\b", fuente)
            if not boletin and m:
                boletin = m.group(1)
        previas[vid] = {
            "id": entero(vid) or vid, "fecha": fecha, "desc": desc[:600],
            "tipo": texto(raiz_v, "Tipo") or texto(v, "Tipo"),
            "res": texto(raiz_v, "Resultado") or texto(v, "Resultado"),
            "quorum": texto(raiz_v, "Quorum") or texto(v, "Quorum"),
            "boletin": boletin, "tot": tot, "ok": cuenta == tot, "mapa": mapa,
        }
        revisar += cuenta != tot
        nuevas += 1
    for v in previas.values():  # quien estaba en el cargo y no aparece en la lista, no votó
        for p in personas:
            if p["cam"] == "d" and p["id"] not in v["mapa"] and en_cargo(p, v.get("fecha", "")):
                v["mapa"][p["id"]] = "N"
    escribir_votaciones("votaciones-camara.json", personas, "d", previas)
    aviso = f"; {len(sin_calce)} diputados de las votaciones no están en la lista" if sin_calce else ""
    aviso += f"; {fallas} detalles no disponibles hoy" if fallas else ""
    return f"{len(previas)} votaciones ({nuevas} nuevas, {revisar} no cuadran con el total){aviso}"


def boletines_para_senado(desde, previas_camara):
    encontrados, error = set(), None
    try:
        d = datetime.strptime(desde, "%Y-%m-%d").strftime("%d/%m/%Y")
        crudo = descargar(f"{SENADO}/tramitacion.php?fecha={d}")
        encontrados |= {m.decode() for m in re.findall(rb"\b(\d{4,5})-\d{2}\b", crudo)}
    except Exception as e:
        error = e
        print(f"  Aviso: no se pudo leer la lista de proyectos del Senado ({e})")
    for v in previas_camara.values():
        if v.get("boletin"):
            encontrados.add(v["boletin"].split("-")[0])
    if error and not encontrados:
        raise RuntimeError(f"No hay proyectos para consultar: {error}")
    return sorted(encontrados, reverse=True)[:MAX_BOLETINES]


def actualizar_votaciones_senado(personas, meta_previa):
    previas = votos_previos("votaciones-senado.json")
    ultima = (meta_previa.get("senado") or {}).get("fecha_datos") or INICIO_PERIODO
    desde = max(INICIO_PERIODO, (datetime.strptime(ultima, "%Y-%m-%d") - timedelta(days=10)).strftime("%Y-%m-%d"))
    boletines = boletines_para_senado(desde, votos_previos("votaciones-camara.json"))
    senadores = [(i, p) for i, p in enumerate(personas) if p["cam"] == "s"]
    leidas, revisar, fallas, ultimo_error = 0, 0, 0, None
    for b in boletines:
        try:
            raiz = leer_xml(descargar(f"{SENADO}/votaciones.php?boletin={b}"))
        except Exception as e:
            fallas, ultimo_error = fallas + 1, e
            print(f"  Aviso: boletín {b}: {e}")
            continue
        time.sleep(PAUSA)
        for v in todos(raiz, "votacion"):
            fecha = fecha_iso(texto(v, "FECHA"))
            if fecha < INICIO_PERIODO:
                continue
            tema = texto(v, "TEMA")
            clave = slug(f"{b}-{fecha}-{texto(v, 'SESION')}-{tema[:80]}")[:120]
            mapa = {}
            for voto in todos(v, "VOTO"):
                i = emparejar(texto(voto, "PARLAMENTARIO"), senadores)
                c = opcion(texto(voto, "SELECCION"))
                if i is not None and c:
                    mapa[personas[i]["id"]] = c
            for p in personas:
                if p["cam"] == "s" and p["id"] not in mapa and en_cargo(p, fecha):
                    mapa[p["id"]] = "N"
            tot = [entero(texto(v, k)) or 0 for k in ("SI", "NO", "ABSTENCION", "PAREO")]
            cuenta = [sum(1 for c in mapa.values() if c == k) for k in "FCAP"]
            previas[clave] = {
                "id": clave, "fecha": fecha, "boletin": b, "desc": tema[:600],
                "tipo": texto(v, "TIPOVOTACION"), "etapa": texto(v, "ETAPA"), "quorum": texto(v, "QUORUM"),
                "tot": [tot[0], tot[1], tot[2], 0], "pareos": tot[3], "ok": cuenta == tot, "mapa": mapa,
            }
            revisar += cuenta != tot
            leidas += 1
    if boletines and fallas == len(boletines):
        raise RuntimeError(f"No se pudo leer ningún boletín del Senado: {ultimo_error}")
    escribir_votaciones("votaciones-senado.json", personas, "s", previas)
    return f"{len(previas)} votaciones ({leidas} leídas hoy de {len(boletines)} boletines, {revisar} no cuadran)"


# ---------- proyectos de ley (título, tipo y autores) ----------

def clave_boletin(b):
    """El número antes del guion identifica al proyecto (el sufijo es la comisión)."""
    m = re.match(r"\s*(\d+)", b or "")
    return m.group(1) if m else ""


def proyecto_desde_xml(pl, por_did, senadores=None, cache=None):
    autores = []
    for a in todos(pl, "ParlamentarioAutor"):
        p = por_did.get(texto(hijo(a, "Diputado"), "Id"))
        sen = hijo(a, "Senador")
        if p is None and senadores and sen is not None:
            nombre = " ".join(x for x in (texto(sen, "Nombre"), texto(sen, "ApellidoPaterno"), texto(sen, "ApellidoMaterno")) if x)
            if nombre:
                if nombre not in cache:
                    i = emparejar(nombre, senadores)
                    cache[nombre] = None if i is None else dict(senadores)[i]
                p = cache[nombre]
        if p and p["id"] not in autores:
            autores.append(p["id"])
    bol = texto(pl, "NumeroBoletin")
    return clave_boletin(bol), {
        "id": texto(pl, "Id"), "b": bol, "n": " ".join(texto(pl, "Nombre").split())[:400],
        "t": texto(pl, "TipoIniciativa"), "f": fecha_iso(texto(pl, "FechaIngreso")),
        "o": texto(pl, "CamaraOrigen"), "a": autores,
    }


def es_mocion(pr):
    return "mocion" in sin_tildes(pr.get("t", "")).lower()


def actualizar_proyectos(personas):
    """Nombres, tipo y autores de los proyectos.

    Las listas por año no traen a los autores. Por eso cada moción del período se lee
    una vez con retornarProyectoLey, y queda marcada con "ac" (autores completos).
    """
    datos = cargar("proyectos.json", {"proyectos": {}})
    pro = datos.get("proyectos", {})
    por_did = {p["did"]: p for p in personas if p["cam"] == "d" and p.get("did")}
    senadores = [(i, p) for i, p in enumerate(personas) if p["cam"] == "s"]
    cache = {}
    del_periodo, avisos = 0, []
    for anno in range(int(INICIO_PERIODO[:4]), date.today().year + 1):
        for metodo in ("retornarMocionesXAnno", "retornarMensajesXAnno"):
            try:
                raiz = leer_xml(descargar(f"{CAMARA}/WSLegislativo.asmx/{metodo}?prmAnno={anno}"))
            except Exception as e:
                avisos.append(f"{metodo} {anno}: {e}")
                continue
            for pl in todos(raiz, "ProyectoLey"):
                bol, info = proyecto_desde_xml(pl, por_did, senadores, cache)
                if not bol or info["f"] < INICIO_PERIODO:
                    continue
                previo = pro.get(bol) or {}
                if previo.get("ac"):  # ya se leyeron sus autores: se conservan
                    info["a"], info["ac"] = previo.get("a", []), True
                    info["id"] = info["id"] or previo.get("id", "")
                pro[bol] = info
                del_periodo += 1
    votados = {v["boletin"] for v in votos_previos("votaciones-camara.json").values() if v.get("boletin")}
    pedir = {}
    for b in sorted(votados):
        if not (pro.get(clave_boletin(b)) or {}).get("n"):
            pedir.setdefault(clave_boletin(b), b)
    for k, pr in sorted(pro.items(), key=lambda x: x[1].get("f", ""), reverse=True):
        if pr.get("f", "") >= INICIO_PERIODO and es_mocion(pr) and not pr.get("ac"):
            pedir.setdefault(k, pr.get("b") or k)
    leidos, fallas, error = 0, 0, None
    for k, b in list(pedir.items())[:MAX_PROYECTOS]:
        pl = None
        for valor in dict.fromkeys((b, b.split("-")[0])):
            try:
                raiz = leer_xml(descargar(f"{CAMARA}/WSLegislativo.asmx/retornarProyectoLey?prmNumeroBoletin={valor}", intentos=2))
            except Exception as e:
                error = e
                continue
            pl = raiz if raiz.tag.lower() == "proyectoley" else (todos(raiz, "ProyectoLey") or [None])[0]
            if pl is not None and texto(pl, "Nombre"):
                break
            pl = None
        time.sleep(PAUSA)
        if pl is None:
            fallas += 1
            if fallas >= 25 and leidos == 0:
                break  # el servicio no responde: se intenta mañana
            continue
        _, info = proyecto_desde_xml(pl, por_did, senadores, cache)
        info["b"] = info["b"] or b
        info["ac"] = True
        pro[k] = info
        leidos += 1
    if not pro and (avisos or error):
        raise RuntimeError(f"No se pudo leer ningún proyecto: {avisos[:1] or error}")
    mociones = [pr for pr in pro.values() if pr.get("f", "") >= INICIO_PERIODO and es_mocion(pr)]
    completos = bool(mociones) and not avisos and all(pr.get("ac") for pr in mociones)
    guardar("proyectos.json", {"desde": INICIO_PERIODO, "autores_completos": completos, "proyectos": pro})
    faltan = sum(1 for pr in mociones if not pr.get("ac"))
    extra = f"; avisos: {avisos[0][:120]}" if avisos else ""
    return (f"{len(pro)} proyectos ({del_periodo} presentados en el período, {leidos} leídos uno a uno, "
            f"{fallas} fallas, {faltan} mociones sin autores todavía){extra}")


# ---------- asistencia a la Sala ----------

def codigo_asistencia(tipo, justificacion):
    t = " ".join(palabras(tipo))
    ausente = "no asist" in t or "inasist" in t or "ausen" in t or t == "no"
    if not ausente and ("asist" in t or "present" in t):
        return "A"
    return "J" if justificacion else "I"


def lista_asistencia(contenedor, por_did, etiquetas):
    mapa, just = {}, {}
    for a in todos(contenedor, "Asistencia"):
        p = por_did.get(texto(hijo(a, "Diputado"), "Id"))
        if not p:
            continue
        tipo, j = texto(a, "TipoAsistencia"), hijo(a, "Justificacion")
        nombre_j = texto(j, "Nombre") if j is not None else ""
        c = codigo_asistencia(tipo, nombre_j)
        clave = f"{tipo or '?'}{' + justificación' if nombre_j else ''}"
        etiquetas[clave] = etiquetas.get(clave, 0) + 1
        mapa[p["id"]] = c
        if c == "J" and nombre_j:
            just[p["id"]] = nombre_j[:80]
    return mapa, just


def actualizar_asistencia(personas):
    previo = cargar("asistencia.json", {"orden": [], "sesiones": []})
    orden_previo = previo.get("orden", [])
    sesiones = {}
    for s in previo.get("sesiones", []):
        s = dict(s)
        s["mapa"] = {pid: c for pid, c in zip(orden_previo, s.pop("v", "")) if c != "-"}
        sesiones[str(s["id"])] = s
    hoy = date.today().isoformat()
    lista = []
    for anno in range(int(INICIO_PERIODO[:4]), date.today().year + 1):
        raiz = leer_xml(descargar(f"{CAMARA}/WSSala.asmx/retornarSesionesXAnno?prmAnno={anno}"))
        lista += todos(raiz, "Sesion") or todos(raiz, "SesionSala")
    por_did = {p["did"]: p for p in personas if p["cam"] == "d" and p.get("did")}
    etiquetas, nuevas, detalles, fallas = {}, 0, 0, 0
    for s in lista:
        sid, fecha = texto(s, "Id"), fecha_iso(texto(s, "FechaInicio"))
        if not sid or fecha < INICIO_PERIODO or fecha > hoy or sid in sesiones:
            continue
        mapa, just = lista_asistencia(hijo(s, "ListadoAsistencia"), por_did, etiquetas) if hijo(s, "ListadoAsistencia") is not None else ({}, {})
        if not mapa:
            if detalles >= MAX_SESIONES:
                continue
            detalles += 1
            try:
                det = leer_xml(descargar(f"{CAMARA}/WSSala.asmx/retornarSesionAsistencia?prmSesionId={sid}", intentos=2))
            except Exception as e:
                fallas += 1
                if fallas >= 25 and nuevas == 0:
                    raise RuntimeError(f"La Cámara no entregó la asistencia de ninguna sesión: {e}")
                continue  # por ejemplo, una sesión que no se hizo; se intenta de nuevo mañana
            finally:
                time.sleep(PAUSA)
            mapa, just = lista_asistencia(det, por_did, etiquetas)
        if not mapa:
            continue  # sesión sin lista de asistencia (por ejemplo, no se realizó)
        sesiones[sid] = {"id": entero(sid) or sid, "fecha": fecha, "num": texto(s, "Numero"),
                         "tipo": texto(s, "Tipo"), "j": just, "mapa": mapa}
        nuevas += 1
    if not sesiones:
        raise RuntimeError("La Cámara no entregó listas de asistencia")
    orden = [p["id"] for p in personas if p["cam"] == "d"]
    salida = []
    for s in sorted(sesiones.values(), key=lambda x: (x["fecha"], str(x["id"]))):
        s = dict(s)
        mapa = s.pop("mapa")
        s["v"] = "".join(mapa.get(pid, "-") for pid in orden)
        salida.append(s)
    guardar("asistencia.json", {"orden": orden, "sesiones": salida})
    tipos = ", ".join(f"{k}: {v}" for k, v in sorted(etiquetas.items(), key=lambda x: -x[1])[:5])
    extra = f"; {fallas} sesiones sin lista hoy" if fallas else ""
    return f"{len(salida)} sesiones ({nuevas} nuevas){extra}{'; tipos leídos: ' + tipos if tipos else ''}"


# ---------- principal ----------

def main():
    os.makedirs(DATA, exist_ok=True)
    personas = cargar("personas.json", None)
    if not personas:
        print("Falta data/personas.json")
        return 1
    meta = cargar("meta.json", {})
    hoy = date.today().isoformat()
    try:
        from zoneinfo import ZoneInfo
        ahora = datetime.now(ZoneInfo("America/Santiago"))
    except Exception:
        ahora = datetime.now(timezone.utc)
    nueva = {"actualizado": ahora.isoformat(timespec="minutes")}
    pasos = [
        ("diputados", lambda: actualizar_diputados(personas)),
        ("senadores", lambda: actualizar_senadores(personas)),
        ("camara", lambda: actualizar_votaciones_camara(personas)),
        ("proyectos", lambda: actualizar_proyectos(personas)),
        ("asistencia", lambda: actualizar_asistencia(personas)),
        ("senado", lambda: actualizar_votaciones_senado(personas, meta)),
    ]
    for nombre, paso in pasos:
        print(f"* {nombre}...")
        try:
            resumen = paso()
            nueva[nombre] = {"ok": True, "resumen": resumen, "fecha_datos": hoy}
            print(f"  {resumen}")
        except Exception as e:
            previo = meta.get(nombre) or {}
            nueva[nombre] = {"ok": False, "error": str(e)[:300], "fecha_datos": previo.get("fecha_datos")}
            print(f"  ERROR: {e}")
        if nombre in ("diputados", "senadores"):
            guardar("personas.json", personas)
    guardar("meta.json", nueva)
    return 0


if __name__ == "__main__":
    sys.exit(main())
