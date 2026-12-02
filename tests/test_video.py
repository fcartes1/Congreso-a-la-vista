"""Revisa que la plantilla de video se pueda dibujar para una diputada o diputado y para una senadora o senador."""
import os
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "video"))

try:
    import PIL  # noqa: F401
    HAY_PIL = True
except ImportError:
    HAY_PIL = False


@unittest.skipUnless(HAY_PIL, "Pillow no está instalado")
class PruebaVideo(unittest.TestCase):
    def test_escenas(self):
        import generar_video as g
        datos = g.Datos()
        for cam in ("d", "s"):
            p = next(x for x in datos.personas if x["cam"] == cam)
            esc = g.escenas(datos, p)
            self.assertGreaterEqual(len(esc), 3)
            self.assertAlmostEqual(sum(s for s, _ in esc), 60.0, places=3)
            self.assertEqual(esc[0][1].size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
