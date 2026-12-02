"""Crea un video vertical de 1 minuto por cada diputada, diputado, senadora y senador.

Usa solo los datos de la carpeta data. Todas las personas tienen el mismo formato,
con hechos verificables (zona, partido, asistencia, proyectos y votos).
No usa fotos ni opiniones.

Uso:
    python3 video/generar_video.py luis-malla-valenzuela enrique-lee-flores
    python3 video/generar_video.py --todas
Necesita Pillow (pip install pillow) y ffmpeg.
Los videos quedan en la carpeta videos/ (no se suben al repositorio).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata

from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
DATA = os.path.join(RAIZ, "data")
SALIDA = os.path.join(RAIZ, "videos")
FUENTES = os.path.join(AQUI, "fuentes")
URL = "fcartes1.github.io/Congreso-a-la-vista"

W, H, FPS, TOTAL = 1080, 1920, 30, 60.0
IZQ, DER = 90, 900          # deja libre el borde derecho (botones de TikTok y Reels)
ARRIBA, ABAJO = 170, 1450   # deja libre la parte de abajo (texto de la publicación)

TINTA, PAPEL, AZUL, AMARILLO = "#15171c", "#ffffff", "#2337d6", "#ffe14d"
GRIS, LINEA = "#4a4f5c", "#d3d6dc"
VOTO = {"F": ("A favor", "Sí"), "C": ("En contra", "No"), "A": ("Abstención", "="),
        "D": ("Dispensado", ""), "P": ("Pareo", "P"), "N": ("No votó", "–")}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def fuente(peso, tam):
    return ImageFont.truetype(os.path.join(FUENTES, f"FiraSans-{peso}.ttf"), tam)


def cargar(nombre, defecto=None):
    try:
        with open(os.path.join(DATA, nombre), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def fecha(iso):
    try:
        y, m, d = (int(x) for x in iso[:10].split("-"))
        return f"{d} de {MESES[m - 1]} de {y}"
    except (ValueError, IndexError):
        return ""


def corto(t, n):
    t = " ".join((t or "").split())
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0] + "…"


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


# ---------- datos de una persona ----------

class Datos:
    def __init__(self):
        self.personas = cargar("personas.json", [])
        self.por_id = {p["id"]: p for p in self.personas}
        self.dest = cargar("destacadas.json", [])
        self.terr = cargar("territorio.json", {})
        self.reg = {r["k"]: r for r in self.terr.get("regiones", [])}
        self.reg_dist = {d: r for r in self.terr.get("regiones", []) for d in r["distritos"]}
        self.ofi = {"d": cargar("votaciones-camara.json"), "s": cargar("votaciones-senado.json")}
        self.asis = cargar("asistencia.json")
        pj = cargar("proyectos.json", {}) or {}
        self.pro = pj.get("proyectos", {}) if pj.get("autores_completos") else {}
        self.pro_desde = pj.get("desde", "2026-03-11")
        meta = cargar("meta.json", {}) or {}
        self.al_dia = fecha(meta.get("actualizado", ""))
        self.autores = {}
        for k, pr in self.pro.items():
            for pid in pr.get("a", []):
                self.autores.setdefault(pid, []).append(pr)
        self.hay_sen = any(self.por_id.get(pid, {}).get("cam") == "s" for pid in self.autores)

    def partido(self, p):
        cod = p.get("partido") or "IND"
        nombres = self.terr.get("partidos", {})
        if cod.startswith("IND"):
            base = cod[4:]
            return "Independiente" + (f", en cupo de {nombres.get(base, base)}" if base else "")
        return nombres.get(cod, cod)

    def zona(self, p):
        if p["cam"] == "d":
            r = self.reg_dist.get(p.get("distrito"), {})
            return f"Distrito {p.get('distrito')}", r.get("nombre", ""), self.terr.get("comunas", {}).get(str(p.get("distrito")), [])
        r = self.reg.get(p.get("region"), {})
        return r.get("nombre", ""), "", None

    def votos_oficiales(self, p):
        f = self.ofi.get(p["cam"]) or {}
        orden = f.get("orden") or []
        if p["id"] not in orden:
            return None
        i = orden.index(p["id"])
        c = {k: 0 for k in VOTO}
        for v in f.get("votaciones", []):
            k = (v.get("v") or "")[i:i + 1]
            if k in c:
                c[k] += 1
        return c

    def asistencia(self, p):
        a = self.asis or {}
        orden = a.get("orden") or []
        if p["cam"] != "d" or p["id"] not in orden:
            return None
        i = orden.index(p["id"])
        c = {"A": 0, "J": 0, "I": 0}
        for s in a.get("sesiones", []):
            k = (s.get("v") or "")[i:i + 1]
            if k in c:
                c[k] += 1
        return c if sum(c.values()) else None

    def proyectos(self, p):
        if not self.pro or (p["cam"] == "s" and not self.hay_sen):
            return None
        L = [pr for pr in self.autores.get(p["id"], [])
             if "mocion" in sin_tildes(pr.get("t", "")).lower() and pr.get("f", "") >= self.pro_desde]
        return sorted(L, key=lambda x: x.get("f", ""), reverse=True)

    def destacadas(self, p):
        L = [v for v in self.dest if v.get("cam") == p["cam"] and (v.get("votos") or {}).get(p["id"])]
        return sorted(L, key=lambda v: v.get("fecha", ""), reverse=True)[:3]


# ---------- dibujo ----------

class Lienzo:
    def __init__(self):
        self.img = Image.new("RGB", (W, H), PAPEL)
        self.d = ImageDraw.Draw(self.img)

    def ancho(self, t, f):
        return self.d.textlength(t, font=f)

    def lineas(self, t, f, ancho):
        res, act = [], ""
        for w in t.split():
            prueba = (act + " " + w).strip()
            if self.ancho(prueba, f) <= ancho or not act:
                act = prueba
            else:
                res.append(act)
                act = w
        if act:
            res.append(act)
        return res

    def texto(self, x, y, t, f, color=TINTA, ancho=DER - IZQ, interlinea=1.22, max_lineas=None):
        L = self.lineas(t, f, ancho)
        if max_lineas and len(L) > max_lineas:
            L = L[:max_lineas]
            L[-1] = corto(L[-1] + " …", len(L[-1]))
        alto = int(f.size * interlinea)
        for i, linea in enumerate(L):
            self.d.text((x, y + i * alto), linea, font=f, fill=color)
        return y + len(L) * alto

    def ajustar(self, t, peso, grande, chico, ancho, max_lineas):
        for tam in range(grande, chico - 1, -2):
            f = fuente(peso, tam)
            L = self.lineas(t, f, ancho)
            if len(L) <= max_lineas and all(self.ancho(x, f) <= ancho for x in L):
                return f
        return fuente(peso, chico)

    def marca(self):
        f = fuente("Black", 40)
        self.d.rectangle([IZQ, ARRIBA + 34, IZQ + self.ancho("Congreso a la Vista", f), ARRIBA + 52], fill=AMARILLO)
        self.d.text((IZQ, ARRIBA), "Congreso a la Vista", font=f, fill=TINTA)

    def pregunta(self, t, y=ARRIBA + 120):
        f = fuente("Black", 58)
        w = self.ancho(t, f)
        self.d.rectangle([IZQ - 18, y - 10, IZQ + w + 18, y + 78], fill=AMARILLO)
        self.d.text((IZQ, y), t, font=f, fill=TINTA)
        return y + 130

    def centrar(self, desde, hasta):
        """Mueve el bloque de contenido para que quede al centro del espacio libre."""
        libre = (ABAJO - 70) - desde
        alto = hasta - desde
        mover = max(0, (libre - alto) // 2)
        if mover:
            bloque = self.img.crop((0, desde, W, hasta))
            self.d.rectangle([0, desde, W, hasta], fill=PAPEL)
            self.img.paste(bloque, (0, desde + mover))

    def pie(self, t):
        self.d.line([IZQ, ABAJO - 26, DER, ABAJO - 26], fill=LINEA, width=3)
        self.texto(IZQ, ABAJO, t, fuente("Medium", 32), GRIS, max_lineas=2)

    def voto(self, x, y, k, tam=92):
        etiqueta = VOTO[k][1]
        caja = [x, y, x + tam, y + tam]
        if k == "F":
            self.d.rectangle(caja, fill=AZUL)
            color = PAPEL
        elif k == "C":
            self.d.rectangle(caja, fill=TINTA)
            color = PAPEL
        elif k == "A":
            self.d.rectangle(caja, fill=AMARILLO, outline=TINTA, width=5)
            color = TINTA
        elif k == "D":
            rayas = Image.new("RGB", (tam, tam), PAPEL)
            dr = ImageDraw.Draw(rayas)
            for i in range(-tam, tam * 2, 18):
                dr.line([(i, tam), (i + tam, 0)], fill=LINEA, width=6)
            self.img.paste(rayas, (x, y))
            self.d.rectangle(caja, outline=TINTA, width=5)
            color = TINTA
        else:
            for i in range(0, tam, 18):  # borde punteado
                for a, b in (((x + i, y), (x + i + 9, y)), ((x + i, y + tam), (x + i + 9, y + tam)), ((x, y + i), (x, y + i + 9)), ((x + tam, y + i), (x + tam, y + i + 9))):
                    self.d.line([a, b], fill=GRIS, width=5)
            color = GRIS
        if etiqueta:
            f = fuente("Black", int(tam * 0.46))
            self.d.text((x + tam / 2, y + tam / 2), etiqueta, font=f, fill=color, anchor="mm")


def escenas(datos, p):
    """Devuelve una lista de (segundos, imagen)."""
    dip = p["cam"] == "d"
    zona1, zona2, comunas = datos.zona(p)
    fuente_txt = (f"Datos del Congreso, revisados el {datos.al_dia}. " if datos.al_dia else "Datos del Congreso. ") + "Fuentes en la app."
    lista = []

    # 1. Quién es
    c = Lienzo()
    c.marca()
    y = c.pregunta("¿Quién te representa?")
    y0 = y
    y = c.texto(IZQ, y + 30, ("Cámara de Diputadas y Diputados" if dip else "Senado"), fuente("Bold", 44), GRIS)
    f = c.ajustar(p["nombre"], "Black", 132, 84, DER - IZQ, 3)
    y = c.texto(IZQ, y + 30, p["nombre"], f, interlinea=1.08)
    y = c.texto(IZQ, y + 40, datos.partido(p), fuente("Bold", 60), AZUL)
    y = c.texto(IZQ, y + 30, zona1 + (f", {zona2}" if zona2 else ""), fuente("Medium", 56))
    c.centrar(y0, y)
    c.pie(fuente_txt)
    lista.append((7, c.img))

    # 2. A quién representa
    c = Lienzo()
    c.marca()
    y = c.pregunta("¿A quién representa?")
    y0 = y
    if dip:
        y = c.texto(IZQ, y + 20, f"Al distrito {p.get('distrito')}, en la {zona2}.", fuente("Bold", 64))
        txt = ", ".join(comunas) + "."
        f = c.ajustar(txt, "Medium", 58, 30, DER - IZQ, 11)
        y = c.texto(IZQ, y + 40, txt, f, GRIS, max_lineas=12)
    else:
        y = c.texto(IZQ, y + 20, f"A toda la {zona1}.", fuente("Bold", 64))
        y = c.texto(IZQ, y + 30, "Todas las comunas de la región votan por sus senadoras y senadores.", fuente("Medium", 48), GRIS)
    a, b = (p.get("per") or "").replace("-", "–").split("–") if "–" in (p.get("per") or "") else ("", "")
    if a and b:
        y = c.texto(IZQ, y + 60, f"En el cargo desde marzo de {a} hasta marzo de {b}.", fuente("Bold", 58))
    c.centrar(y0, y)
    c.pie(fuente_txt)
    lista.append((8, c.img))

    # 3. Asistencia (solo cuando hay datos)
    asis = datos.asistencia(p)
    if asis:
        tot = sum(asis.values())
        c = Lienzo()
        c.marca()
        y = c.pregunta("¿Va a las sesiones?")
        y0 = y
        cifra = f"{asis['A']} de {tot}"
        c.d.text((IZQ, y + 10), cifra, font=c.ajustar(cifra, "Black", 230, 120, DER - IZQ, 1), fill=TINTA)
        y = c.texto(IZQ, y + 290, "Sesiones de la Sala a las que fue desde marzo de 2026.", fuente("Bold", 60))
        vez = lambda n: "1 vez" if n == 1 else f"{n} veces"
        y = c.texto(IZQ, y + 50, f"Faltó con justificación {vez(asis['J'])}.", fuente("Medium", 54))
        y = c.texto(IZQ, y + 14, f"Faltó sin justificación {vez(asis['I'])}.", fuente("Medium", 54))
        y = c.texto(IZQ, y + 40, "No cuenta las comisiones.", fuente("Medium", 40), GRIS)
        c.centrar(y0, y)
        c.pie(fuente_txt)
        lista.append((9, c.img))

    # 4. Proyectos presentados
    pro = datos.proyectos(p)
    if pro is not None:
        c = Lienzo()
        c.marca()
        y = c.pregunta("¿Qué proyectos firmó?")
        y0 = y
        c.d.text((IZQ, y + 10), str(len(pro)), font=fuente("Black", 230), fill=TINTA)
        y = c.texto(IZQ, y + 290, ("proyecto de ley" if len(pro) == 1 else "proyectos de ley") + " desde marzo de 2026. Se llaman mociones.", fuente("Bold", 58))
        for pr in pro[:2]:
            c.d.rectangle([IZQ, y + 44, IZQ + 10, y + 44 + 170], fill=AMARILLO)
            y2 = c.texto(IZQ + 36, y + 40, corto(pr.get("n", ""), 110), fuente("Medium", 46), max_lineas=3, ancho=DER - IZQ - 36)
            y = max(y2, y + 210)
        c.centrar(y0, y)
        c.pie(fuente_txt)
        lista.append((9, c.img))

    # 5. Cómo votó
    dest = datos.destacadas(p)
    tot_v = datos.votos_oficiales(p)
    if dest or tot_v:
        c = Lienzo()
        c.marca()
        y = c.pregunta("¿Cómo votó?")
        y0 = y
        for v in dest:
            k = v["votos"][p["id"]]
            c.voto(IZQ, y + 10, k)
            yt = c.texto(IZQ + 124, y, v.get("titulo", ""), fuente("Bold", 52), ancho=DER - IZQ - 124, max_lineas=2)
            yt = c.texto(IZQ + 124, yt + 4, VOTO[k][0] + ". " + fecha(v.get("fecha", "")).capitalize() + ".", fuente("Medium", 42), GRIS, ancho=DER - IZQ - 124)
            y = max(yt, y + 110) + 46
        if tot_v:
            votó = sum(tot_v[k] for k in "FCAD")
            total = votó + tot_v["N"] + tot_v["P"]
            if total:
                y = c.texto(IZQ, y + 20, f"En total, votó en {votó} de {total} votaciones de la Sala desde marzo de 2026.", fuente("Bold", 52))
        c.centrar(y0, y)
        c.pie(fuente_txt)
        lista.append((15, c.img))

    # 6. Cierre
    c = Lienzo()
    c.marca()
    y = c.pregunta("Revisa todo")
    y0 = y
    y = c.texto(IZQ, y + 30, "Sus votos, su asistencia y sus proyectos. En lectura fácil.", fuente("Black", 74), interlinea=1.12)
    c.d.rectangle([IZQ - 18, y + 50, DER + 40, y + 190], outline=TINTA, width=6)
    f = c.ajustar(URL, "Bold", 52, 30, DER + 40 - IZQ - 24, 1)
    c.d.text((IZQ + 6, y + 120), URL, font=f, fill=AZUL, anchor="lm")
    y = c.texto(IZQ, y + 250, "Gratis. Sin publicidad. Sin rankings.", fuente("Bold", 50))
    y = c.texto(IZQ, y + 20, "Todas las personas aparecen con el mismo formato.", fuente("Medium", 44), GRIS)
    c.centrar(y0, y)
    c.pie("Proyecto ciudadano e independiente. No pertenece al Congreso ni a ningún partido.")
    lista.append((7, c.img))

    escala = TOTAL / sum(s for s, _ in lista)
    return [(s * escala, img) for s, img in lista]


def ffmpeg(*args):
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])


def generar(datos, p, carpeta=SALIDA):
    os.makedirs(carpeta, exist_ok=True)
    tmp = tempfile.mkdtemp()
    try:
        partes, inicio = [], 0.0
        for n, (seg, img) in enumerate(escenas(datos, p)):
            png = os.path.join(tmp, f"e{n}.png")
            img.save(png)
            final = os.path.join(tmp, f"e{n}.mp4")
            parcial = os.path.join(tmp, f"e{n}.tmp.mp4")
            entrada = ",fade=t=in:st=0:d=0.35:color=white" if n else ""  # la primera escena no se aclara: es la portada
            filtro = (f"[0:v]format=yuv420p,loop=-1:1,trim=duration={seg:.3f},setpts=PTS-STARTPTS{entrada}[f];"
                      f"color=c=0xffe14d:s={W}x14:r={FPS}[b];"
                      f"[f][b]overlay=x='-{W}+{W}*({inicio:.3f}+t)/{TOTAL}':y=0:shortest=1,format=yuv420p[v]")
            ffmpeg("-framerate", str(FPS), "-i", png, "-filter_complex", filtro, "-map", "[v]",
                   "-t", f"{seg:.3f}", "-r", str(FPS), "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                   "-pix_fmt", "yuv420p", parcial)
            os.replace(parcial, final)
            partes.append(final)
            inicio += seg
        lista = os.path.join(tmp, "lista.txt")
        with open(lista, "w") as f:
            f.writelines(f"file '{x}'\n" for x in partes)
        unido = os.path.join(tmp, "unido.mp4")
        ffmpeg("-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", unido)
        destino = os.path.join(carpeta, f"{p['id']}.mp4")
        parcial = destino[:-4] + ".tmp.mp4"
        ffmpeg("-i", unido, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a",
               "-c:v", "copy", "-c:a", "aac", "-shortest", "-movflags", "+faststart", parcial)
        os.replace(parcial, destino)
        return destino
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def guardar_cuadros(datos, p, carpeta):
    """Guarda las escenas como imágenes, para revisarlas sin hacer el video."""
    os.makedirs(carpeta, exist_ok=True)
    for n, (_, img) in enumerate(escenas(datos, p)):
        img.save(os.path.join(carpeta, f"{p['id']}-{n + 1}.png"))


def main(args):
    datos = Datos()
    solo_cuadros = "--cuadros" in args
    ids = [a for a in args if not a.startswith("--")]
    if "--todas" in args:
        ids = [p["id"] for p in datos.personas if p.get("activo", True)]
    if not ids:
        print(__doc__)
        return 1
    for i in ids:
        p = datos.por_id.get(i)
        if not p:
            print(f"No encontré a {i}")
            continue
        if solo_cuadros:
            guardar_cuadros(datos, p, os.path.join(SALIDA, "cuadros"))
            print(f"Cuadros listos: {i}")
        else:
            print(f"Video listo: {generar(datos, p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
