"""Pruebas del actualizador con respuestas simuladas.

Las respuestas siguen el formato publicado por la Cámara
(opendata.camara.cl/camaradiputados/v1) y por el Senado (wspublico).
Se ejecutan con:  python3 -m unittest discover -s tests
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(RAIZ, "scripts"))
import actualizar  # noqa: E402

NS = "http://opendata.camara.cl/camaradiputados/v1"


def personas_semilla():
    """Lista de personas sin los datos que agrega el actualizador (ids oficiales, etc.)."""
    with open(os.path.join(RAIZ, "data", "personas.json"), encoding="utf-8") as f:
        personas = json.load(f)
    for p in personas:
        for k in ("did", "sid", "partido_oficial", "activo", "hasta"):
            p.pop(k, None)
    return personas


def xml_diputados(personas, reemplazo=None):
    filas = []
    for n, p in enumerate(x for x in personas if x["cam"] == "d"):
        nom, *ap = p["nombre"].split(" ")
        if reemplazo and p["id"] == reemplazo[0]:
            nom, ap, hasta = reemplazo[1], reemplazo[2], ""
            did = 9999
        else:
            did, hasta = 1000 + n, ""
        pat = ap[-2] if len(ap) >= 2 else ap[0]
        mat = ap[-1] if len(ap) >= 2 else ""
        filas.append(f"""<DiputadoPeriodo><FechaInicio>2030-03-10T00:00:00</FechaInicio><FechaTermino>{hasta}</FechaTermino>
<Diputado><Id>{did}</Id><Nombre>{nom}</Nombre><Nombre2/><ApellidoPaterno>{pat}</ApellidoPaterno><ApellidoMaterno>{mat}</ApellidoMaterno>
<Militancias><Militancia><FechaInicio>2026-03-11T00:00:00</FechaInicio><FechaTermino/><Partido><Id>1</Id><Nombre>Independientes</Nombre><Alias>IND</Alias></Partido></Militancia></Militancias></Diputado>
<Distrito><Numero>{p['distrito']}</Numero></Distrito></DiputadoPeriodo>""")
    return f'<?xml version="1.0" encoding="utf-8"?><DiputadosPeriodoColeccion xmlns="{NS}">{"".join(filas)}</DiputadosPeriodoColeccion>'.encode()


def xml_votaciones_anno():
    return f"""<?xml version="1.0" encoding="utf-8"?><VotacionesColeccion xmlns="{NS}">
<Votacion><Id>90885</Id><Descripcion>Ley de Presupuestos 2027 Boletín 18702-05</Descripcion><Fecha>2026-11-09T18:00:00</Fecha><TotalSi>2</TotalSi><TotalNo>1</TotalNo><TotalAbstencion>0</TotalAbstencion><TotalDispensado>0</TotalDispensado><Tipo Valor="1">Proyecto de Ley</Tipo><Resultado Valor="1">Aprobado</Resultado><Quorum Valor="1">Quorum Simple</Quorum></Votacion>
<Votacion><Id>10</Id><Descripcion>Antigua</Descripcion><Fecha>2026-01-10T10:00:00</Fecha><TotalSi>1</TotalSi><TotalNo>0</TotalNo><TotalAbstencion>0</TotalAbstencion><TotalDispensado>0</TotalDispensado></Votacion>
</VotacionesColeccion>""".encode()


def xml_detalle():
    votos = "".join(f'<Voto><Diputado><Id>{d}</Id><Nombre>x</Nombre></Diputado><OpcionVoto Valor="{v}">{t}</OpcionVoto></Voto>'
                    for d, v, t in ((1000, 1, "Afirmativo"), (1001, 1, "Afirmativo"), (1002, 0, "En Contra")))
    return f"""<?xml version="1.0" encoding="utf-8"?><Votacion xmlns="{NS}"><Id>90885</Id><Descripcion>Ley de Presupuestos 2027</Descripcion>
<Fecha>2026-11-09T18:00:00</Fecha><TotalSi>2</TotalSi><TotalNo>1</TotalNo><TotalAbstencion>0</TotalAbstencion><TotalDispensado>0</TotalDispensado>
<Votos>{votos}</Votos><Tipo>Proyecto de Ley</Tipo><Resultado>Aprobado</Resultado><Quorum>Quorum Simple</Quorum></Votacion>""".encode()


def xml_senadores(personas):
    filas = []
    for n, p in enumerate(x for x in personas if x["cam"] == "s"):
        nom, *ap = p["nombre"].split(" ")
        filas.append(f"<senador><PARLID>{500 + n}</PARLID><PARLNOMBRE>{nom}</PARLNOMBRE><PARLAPELLIDOPATERNO>{ap[0]}</PARLAPELLIDOPATERNO>"
                     f"<PARLAPELLIDOMATERNO>{ap[-1]}</PARLAPELLIDOMATERNO><REGION>x</REGION><PARTIDO>x</PARTIDO></senador>")
    return f'<?xml version="1.0" encoding="ISO-8859-1"?><senadores>{"".join(filas)}</senadores>'.encode("latin-1", "replace")


def xml_votaciones_senado():
    return """<?xml version="1.0" encoding="UTF-8"?><votaciones><votacion><SESION>40</SESION><FECHA>24/06/2026</FECHA>
<TEMA>Proyecto de reconstrucción nacional, en general</TEMA><SI>2</SI><NO>1</NO><ABSTENCION>0</ABSTENCION><PAREO>0</PAREO>
<QUORUM>Quórum simple</QUORUM><TIPOVOTACION>General</TIPOVOTACION><ETAPA>Segundo trámite</ETAPA><DETALLE_VOTACION>
<VOTO><PARLAMENTARIO>Lee Flores, Enrique</PARLAMENTARIO><SELECCION>Si</SELECCION></VOTO>
<VOTO><PARLAMENTARIO>Trisotti Martínez, Renzo</PARLAMENTARIO><SELECCION>Si</SELECCION></VOTO>
<VOTO><PARLAMENTARIO>Mirosevic Verdugo, Vlado</PARLAMENTARIO><SELECCION>No</SELECCION></VOTO>
</DETALLE_VOTACION></votacion></votaciones>""".encode()


def xml_mociones(anno):
    if anno != "2026":
        return f'<?xml version="1.0"?><ProyectosLeyColeccion xmlns="{NS}"/>'.encode()
    return f"""<?xml version="1.0" encoding="utf-8"?><ProyectosLeyColeccion xmlns="{NS}">
<ProyectoLey><Id>1</Id><NumeroBoletin>18300-07</NumeroBoletin><Nombre>Modifica el Código Civil   en materia de arriendos</Nombre>
<FechaIngreso>2026-05-04T00:00:00</FechaIngreso><TipoIniciativa Valor="2">Moción</TipoIniciativa><CamaraOrigen Valor="1">Cámara de Diputados</CamaraOrigen>
<Autores></Autores></ProyectoLey>
<ProyectoLey><Id>2</Id><NumeroBoletin>17000-07</NumeroBoletin><Nombre>Proyecto del período anterior</Nombre>
<FechaIngreso>2025-05-04T00:00:00</FechaIngreso><TipoIniciativa>Moción</TipoIniciativa></ProyectoLey>
</ProyectosLeyColeccion>""".encode()


def xml_proyecto(boletin):
    if boletin.startswith("18300"):
        return f"""<?xml version="1.0" encoding="utf-8"?><ProyectoLey xmlns="{NS}"><Id>1</Id><NumeroBoletin>18300-07</NumeroBoletin>
<Nombre>Modifica el Código Civil en materia de arriendos</Nombre><FechaIngreso>2026-05-04T00:00:00</FechaIngreso>
<TipoIniciativa Valor="2">Moción</TipoIniciativa><CamaraOrigen>Cámara de Diputados</CamaraOrigen>
<Autores><ParlamentarioAutor><Orden>1</Orden><Diputado><Id>1001</Id><Nombre>x</Nombre></Diputado></ParlamentarioAutor>
<ParlamentarioAutor><Orden>2</Orden><Diputado><Id>1002</Id><Nombre>y</Nombre></Diputado></ParlamentarioAutor>
<ParlamentarioAutor><Orden>3</Orden><Senador><Id>77</Id><Nombre>Pedro</Nombre><ApellidoPaterno>Araya</ApellidoPaterno><ApellidoMaterno>Guerrero</ApellidoMaterno></Senador></ParlamentarioAutor></Autores></ProyectoLey>""".encode()
    if not boletin.startswith("18702"):
        raise RuntimeError("404")
    return f"""<?xml version="1.0" encoding="utf-8"?><ProyectoLey xmlns="{NS}"><Id>9</Id><NumeroBoletin>18702-05</NumeroBoletin>
<Nombre>De Presupuestos del Sector Público correspondiente al año 2027</Nombre><FechaIngreso>2026-09-30T00:00:00</FechaIngreso>
<TipoIniciativa Valor="1">Mensaje</TipoIniciativa><CamaraOrigen>Cámara de Diputados</CamaraOrigen><Autores/></ProyectoLey>""".encode()


def xml_sesiones_anno(anno):
    if anno != "2026":
        return f'<?xml version="1.0"?><SesionesSalaColeccion xmlns="{NS}"/>'.encode()
    return f"""<?xml version="1.0" encoding="utf-8"?><SesionesSalaColeccion xmlns="{NS}">
<Sesion><Id>4001</Id><Numero>80</Numero><FechaInicio>2026-11-09T10:00:00</FechaInicio><Tipo>Ordinaria</Tipo><Estado>Celebrada</Estado><ListadoAsistencia/></Sesion>
<Sesion><Id>4002</Id><Numero>81</Numero><FechaInicio>2099-01-01T10:00:00</FechaInicio></Sesion>
<Sesion><Id>4003</Id><Numero>82</Numero><FechaInicio>2026-11-10T10:00:00</FechaInicio></Sesion>
<Sesion><Id>3000</Id><Numero>1</Numero><FechaInicio>2026-01-05T10:00:00</FechaInicio></Sesion>
</SesionesSalaColeccion>""".encode()


def xml_asistencia_sesion():
    filas = (
        (1000, "Asiste", ""), (1001, "No Asiste", "Permiso constitucional"), (1002, "No Asiste", ""),
    )
    cuerpo = "".join(
        f'<Asistencia><TipoAsistencia Valor="1">{t}</TipoAsistencia>'
        + (f'<Justificacion Valor="3"><Nombre>{j}</Nombre><RebajaAsistencia>true</RebajaAsistencia><RebajaQuorum>true</RebajaQuorum></Justificacion>' if j else "")
        + f'<Diputado><Id>{d}</Id><Nombre>x</Nombre></Diputado><TipoTitularAsistencia>Titular</TipoTitularAsistencia></Asistencia>'
        for d, t, j in filas)
    return f"""<?xml version="1.0" encoding="utf-8"?><SesionSala xmlns="{NS}"><Id>4001</Id><Numero>80</Numero>
<FechaInicio>2026-11-09T10:00:00</FechaInicio><ListadoAsistencia>{cuerpo}</ListadoAsistencia></SesionSala>""".encode()


class Prueba(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "personas.json"), "w", encoding="utf-8") as f:
            json.dump(personas_semilla(), f, ensure_ascii=False)
        self.data_original = actualizar.DATA
        actualizar.DATA = self.tmp
        actualizar.PAUSA = 0
        self.descargar_original = actualizar.descargar
        semilla = personas_semilla()
        self.reemplazado = next(p for p in semilla if p["cam"] == "d" and p["distrito"] == 28)["id"]

        def falso(url, intentos=3):
            if "retornarDiputadosPeriodoActual" in url:
                return xml_diputados(semilla, (self.reemplazado, "Ana", ["Pérez", "Soto"]))
            if "retornarVotacionesXAnno" in url:
                return xml_votaciones_anno()
            if "retornarVotacionDetalle" in url:
                return xml_detalle()
            if "retornarMocionesXAnno" in url:
                return xml_mociones(url.split("=")[-1])
            if "retornarMensajesXAnno" in url:
                return f'<?xml version="1.0"?><ProyectosLeyColeccion xmlns="{NS}"/>'.encode()
            if "retornarProyectoLey" in url:
                return xml_proyecto(url.split("=")[-1])
            if "retornarSesionesXAnno" in url:
                return xml_sesiones_anno(url.split("=")[-1])
            if "retornarSesionAsistencia?prmSesionId=4001" in url:
                return xml_asistencia_sesion()
            if "retornarSesionAsistencia?prmSesionId=4003" in url:
                raise RuntimeError("HTTP Error 500")
            if "senadores_vigentes" in url:
                return xml_senadores(semilla)
            if "tramitacion.php" in url:
                return b"<proyectos><proyecto><boletin>18216-05</boletin></proyecto></proyectos>"
            if "votaciones.php?boletin=18216" in url:
                return xml_votaciones_senado()
            if "votaciones.php" in url:
                return b"<votaciones></votaciones>"
            raise RuntimeError("url inesperada " + url)
        actualizar.descargar = falso

    def tearDown(self):
        actualizar.descargar = self.descargar_original
        actualizar.DATA = self.data_original
        shutil.rmtree(self.tmp)

    def leer(self, nombre):
        with open(os.path.join(self.tmp, nombre), encoding="utf-8") as f:
            return json.load(f)

    def test_ejecucion_completa(self):
        self.assertEqual(actualizar.main(), 0)
        meta = self.leer("meta.json")
        for k in ("diputados", "senadores", "camara", "proyectos", "asistencia", "senado"):
            self.assertTrue(meta[k]["ok"], (k, meta[k]))
        personas = self.leer("personas.json")
        self.assertEqual(personas[0]["did"], "1000")
        self.assertTrue(all(p.get("did") for p in personas if p["cam"] == "d" and p.get("activo", True)))
        nueva = [p for p in personas if p["nombre"] == "Ana Pérez Soto"]
        self.assertEqual(len(nueva), 1)
        self.assertEqual(nueva[0]["distrito"], 28)
        salida = next(p for p in personas if p["id"] == self.reemplazado)
        self.assertFalse(salida.get("activo", True))
        self.assertTrue(personas[0]["partido"].startswith(("IND", personas_semilla()[0]["partido"])))
        vc = self.leer("votaciones-camara.json")
        self.assertEqual([v["id"] for v in vc["votaciones"]], [90885])
        v = vc["votaciones"][0]
        self.assertTrue(v["ok"])
        self.assertEqual(v["boletin"], "18702-05")
        self.assertEqual(len(v["v"]), len(vc["orden"]))
        self.assertEqual(v["v"][:3], "FFC")
        self.assertEqual(personas[0]["desde"], "2026-03-11")
        self.assertEqual(v["v"][3], "N")
        vs = self.leer("votaciones-senado.json")
        self.assertEqual(len(vs["votaciones"]), 1)
        s = vs["votaciones"][0]
        self.assertTrue(s["ok"], s)
        self.assertEqual(s["fecha"], "2026-06-24")
        mapa = dict(zip(vs["orden"], s["v"]))
        self.assertEqual(mapa["enrique-lee-flores"], "F")
        self.assertEqual(mapa["vlado-mirosevic-verdugo"], "C")
        pro = self.leer("proyectos.json")["proyectos"]
        self.assertEqual(sorted(pro), ["18300", "18702"])
        self.assertEqual(pro["18300"]["n"], "Modifica el Código Civil en materia de arriendos")
        self.assertEqual(pro["18300"]["t"], "Moción")
        araya = next(p["id"] for p in personas if p["nombre"] == "Pedro Araya Guerrero")
        self.assertEqual(pro["18300"]["a"], [vc["orden"][1], vc["orden"][2], araya])
        self.assertEqual(pro["18300"]["id"], "1")
        self.assertEqual(pro["18702"]["t"], "Mensaje")
        self.assertTrue(pro["18300"]["ac"])
        self.assertTrue(self.leer("proyectos.json")["autores_completos"])
        asis = self.leer("asistencia.json")
        self.assertEqual([x["id"] for x in asis["sesiones"]], [4001])
        ses = asis["sesiones"][0]
        self.assertEqual(ses["v"][:3], "AJI")
        self.assertEqual(ses["j"], {asis["orden"][1]: "Permiso constitucional"})
        self.assertEqual(len(ses["v"]), len(asis["orden"]))

    def test_segunda_ejecucion_no_repite(self):
        actualizar.main()
        llamadas = []
        anterior = actualizar.descargar

        def contar(url, intentos=3):
            llamadas.append(url)
            return anterior(url, intentos)
        actualizar.descargar = contar
        actualizar.main()
        self.assertFalse(any("retornarVotacionDetalle" in u for u in llamadas))
        self.assertFalse(any("retornarProyectoLey" in u for u in llamadas))
        # la sesión que ya se leyó no se pide de nuevo; la que falló se intenta otra vez
        self.assertFalse(any("prmSesionId=4001" in u for u in llamadas))
        self.assertTrue(any("prmSesionId=4003" in u for u in llamadas))
        self.assertEqual(len(self.leer("votaciones-camara.json")["votaciones"]), 1)

    def test_si_falla_la_fuente_se_conservan_los_datos(self):
        actualizar.main()
        antes = self.leer("votaciones-camara.json")

        def caida(url, intentos=3):
            raise RuntimeError("sin conexión")
        actualizar.descargar = caida
        self.assertEqual(actualizar.main(), 0)
        meta = self.leer("meta.json")
        self.assertFalse(meta["camara"]["ok"])
        self.assertFalse(meta["senado"]["ok"])
        self.assertFalse(meta["asistencia"]["ok"])
        self.assertEqual(self.leer("votaciones-camara.json"), antes)
        self.assertEqual(len(self.leer("personas.json")), len(personas_semilla()) + 1)

    def test_opciones_y_nombres(self):
        self.assertEqual(actualizar.opcion("Afirmativo"), "F")
        self.assertEqual(actualizar.opcion("En Contra"), "C")
        self.assertEqual(actualizar.opcion("Abstención"), "A")
        self.assertEqual(actualizar.opcion("Dispensado"), "D")
        self.assertEqual(actualizar.opcion("Pareo"), "P")
        self.assertEqual(actualizar.codigo_partido("Partido Republicano de Chile", "PREP"), "REP")
        self.assertEqual(actualizar.codigo_partido("Evolución Política", "EVOP"), "EVO")
        self.assertEqual(actualizar.codigo_partido("Partido Social Cristiano", "PCCH"), "PSC")
        self.assertEqual(actualizar.codigo_partido("Partido Nuevo de Ejemplo", "PC"), "Partido Nuevo de Ejemplo")
        self.assertEqual(actualizar.codigo_partido("", "UDI"), "UDI")
        self.assertEqual(actualizar.codigo_partido("Partido Acción Humanista", "PAH"), "AH")
        self.assertEqual(actualizar.codigo_partido("Partido Demócratas Chile", "DEM"), "DEM")
        cand = [(i, p) for i, p in enumerate(personas_semilla()) if p["cam"] == "s"]
        i = actualizar.emparejar("Araya Guerrero, Pedro", cand)
        self.assertEqual(personas_semilla()[i]["nombre"], "Pedro Araya Guerrero")
        self.assertEqual(actualizar.fecha_iso("24/06/2026"), "2026-06-24")
        self.assertEqual(actualizar.codigo_asistencia("Asiste", ""), "A")
        self.assertEqual(actualizar.codigo_asistencia("No Asiste", "Licencia médica"), "J")
        self.assertEqual(actualizar.codigo_asistencia("Inasistente", ""), "I")
        self.assertEqual(actualizar.clave_boletin("18189-14"), "18189")


if __name__ == "__main__":
    unittest.main()
