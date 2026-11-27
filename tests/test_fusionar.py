"""Pruebas de scripts/fusionar.py sin red.

Datos
    - Banco de 50 pares etiquetados (30 misma entidad, 20 distinta) de la ficha de fusión
      (docs/investigacion/fusion-prototipo/fusion_eval.py), convertido al esquema del crudo (contratos §3).
      Todo inventado: teléfonos 976 55x xxx y dominios .example.
    - tests/datos/fusionar/crudo_segovia.jsonl: crudo REAL de OSM, Overture y Hotfrog sobre Segovia
      (2026-11-22), recortado a 63 registros y anonimizado (teléfonos, emails, webs y perfiles sustituidos
      de forma consistente por números 921 55x y dominios .example; sin negocios con nombre de persona).
    - El resto de casos se construyen en el propio test con registros mínimos.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_fusionar -v
"""
import contextlib
import copy
import io
import json
import os
import pathlib
import random
import sys
import tempfile
import unittest
from itertools import combinations

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import fusionar as fz  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "fusionar"
HOY = "2026-11-22"

# ---------------------------------------------------------------------------
# Banco de pares (fusion_eval.py), en forma de registro crudo
# ---------------------------------------------------------------------------
_n = [0]


def R(src, name, address=None, cp=None, ll=None, phone=None, web=None, cif=None, cat=None, email=None, status=None,
      fetched='2026-10-15', method=None, verif=None, decisor=None):
    _n[0] += 1
    c = dict(nombre=name, fuente=src, id_fuente='%s-%03d' % (src, _n[0]), direccion=address, cp=cp,
             lat=ll[0] if ll else None, lon=ll[1] if ll else None, telefono_1=phone, web=web, nif=cif, categoria=cat,
             email=email, fecha_captura=fetched,
             metodo=method or ('api' if src in ('osm', 'maps') else 'scrape_estructurado'))
    if status:
        c['extra'] = {'estado': 'permanently_closed'}
    return c


Z = (41.6500, -0.8800)      # origen; 0.001 lat = 111 m, 0.001 lon = 83 m
def at(dn_m=0, de_m=0):
    return (round(Z[0] + dn_m / 111000, 6), round(Z[1] + de_m / 83000, 6))

# (etiqueta 1=misma / 0=distinta, registro A, registro B, nota)
PAIRS = [
 # ---------------- misma entidad (30)
 (1, R('osm', 'Horno San Valero', 'Calle Mayor 14', '50001', at(0, 0), cat='panaderia'),
     R('directorio', 'Panadería Horno S. Valero', 'C/ Mayor, 14', '50001', None, '976 55 50 01', cat='panaderia'), 'abreviatura santo + sin coords'),
 (1, R('directorio', 'Talleres Mecánicos López, S.L.', 'Avda. Navarra 45', '50010', None, '976 555 012'),
     R('maps', 'Talleres Lopez', 'Avenida de Navarra, 45', '50010', at(900, 400), '+34976555012'), 'forma juridica + telefono formatos'),
 (1, R('borme', 'CLINICA DENTAL SONRISA SLP', 'CALLE CONDE ARANDA 8', '50003', None, cif='B12345674'),
     R('web', 'Clínica Dental Sonrisa', 'C/ Conde de Aranda, nº 8, 1º', '50003', None, cif='B12345674', web='https://www.clinicasonrisa.example/'), 'CIF igual'),
 (1, R('osm', 'Peluquería Mª Carmen', 'Calle Delicias 33', '50009', at(300, -500)),
     R('maps', 'Peluqueria Maria Carmen', None, '50009', at(320, -520)), 'Mª = Maria, 30 m'),
 (1, R('maps', 'Bar El Rincón de Pepe', 'Calle Alfonso I 21', '50003', at(-200, 100), cat='bar'),
     R('directorio', 'El Rincon De Pepe Bar', 'C/ Alfonso I, 21', '50003', None, cat='bar'), 'orden de tokens'),
 (1, R('web', 'Ferretería Industrial Arga', 'Av. Alcalde Caballero 23', '50014', None, web='arga-ferreteria.example'),
     R('borme', 'FERRETERIA INDUSTRIAL ARGA SL', 'AVDA. ALCALDE CABALLERO 23', '50014', None), 'web vs BORME solo nombre+direccion'),
 (1, R('maps', 'Gestoría Pilar R.', 'Calle Coso 60', '50004', at(50, 50), '976 555 040'),
     R('directorio', 'Asesoramientos y Servicios del Ebro S.L.', 'Calle Coso 60', '50004', None, '976555040'), 'nombre comercial vs razon social: solo tel+dir'),
 (1, R('osm', 'Cafetería Luna Plena', None, '50005', at(700, 300), web='https://www.cafeteria-lunaplena.example/?utm_source=google'),
     R('directorio', 'Cafeteria Luna Plena', None, '50005', at(780, 310), web='cafeteria-lunaplena.example'), 'dominio con utm, 90 m'),
 (1, R('maps', 'Floristería Las Delicias', 'Calle Delicias 10', '50009', at(310, -480), '(+34) 976 55 50 33'),
     R('directorio', 'Floristeria Delicias', 'C/ Delicias 10', '50009', None, '0034976555033'), 'prefijos de telefono'),
 (1, R('maps', 'Academia Idiomas Atlántico', 'Calle San Miguel 5', '50001', at(100, -60), cat='academia'),
     R('osm', 'Atlántico Academia de Idiomas', None, '50001', at(120, -30), cat='academia'), 'tokens reordenados'),
 (1, R('borme', 'REFORMAS INTEGRALES BEIRA, S.L.U.', 'CL GRAN VIA 40', '50005', None, cif='B50112234'),
     R('web', 'Reformas Beira', None, None, None, cif='B50112234', web='reformasbeira.example'), 'solo CIF + nombre'),
 (1, R('directorio', 'Carnicería Hermanos Gómez', 'Calle Predicadores 7', '50003', None, cat='carniceria'),
     R('maps', 'Carniceria Hnos. Gomez', 'Calle Predicadores 7', '50003', at(600, 150), cat='carniceria'), 'Hnos'),
 (1, R('osm', 'Restaurante La Parra', 'Calle Cinco de Marzo 9', '50004', at(-300, 250), cat='restaurante'),
     R('maps', 'La Parra Restaurante', 'Calle 5 de Marzo, 9', '50004', at(-290, 260), cat='restaurante'), 'numero en letra/cifra no afecta'),
 (1, R('directorio', 'Taller Chapa y Pintura Ebro C.B.', 'Pol. Ind. Cogullada, nave 4', '50014', None, '+34 650 55 50 70'),
     R('maps', 'Chapa y Pintura Ebro', 'Poligono Cogullada nave 4', '50014', at(1500, 900), '650555070'), 'movil igual, 60 m'),
 (1, R('maps', 'Librería Pasaje', 'Paseo Independencia 12', '50004', at(250, 120)),
     R('directorio', 'LIBRERIA EL PASAJE', 'Pº Independencia, 12', '50004', None), 'articulo extra'),
 (1, R('osm', 'Farmacia Lda. Ruiz', 'Calle Mayor 3', '50001', at(30, -10), cat='farmacia'),
     R('maps', 'Farmacia Ruiz', 'Calle Mayor 3', '50001', at(40, -20), cat='farmacia'), 'Lda. extra'),
 (1, R('web', 'Estudio Arquitectura Moreno y Asociados', 'Calle Costa 11', '50001', None, web='morenoasociados.example'),
     R('borme', 'MORENO Y ASOCIADOS ARQUITECTOS SLP', 'CALLE COSTA 11', '50001', None), 'orden/palabras distintas'),
 (1, R('maps', 'Pastelería Dulce Aragón', 'Calle Heroísmo 4', '50003', at(-500, 700), '976 555 091'),
     R('directorio', 'Pasteleria Dulce Aragon', 'C/ Heroismo 4', '50003', at(-500, 700), '612 555 092'), 'dos telefonos del mismo negocio'),
 (1, R('osm', 'Bar Los Arcos', None, '50006', at(520, 600)),
     R('maps', 'Bar Los Arcos', None, '50006', at(530, 610)), 'facil'),
 (1, R('directorio', 'Clínica Veterinaria Huellas', None, '50007', None, '976 555 110'),
     R('web', 'Clinica Veterinaria Huellas SL', None, '50007', None, web='huellasvet.example'), 'solo nombre + cp'),
 (1, R('maps', 'Taller Hnos. Ibáñez', 'Calle Pignatelli 2', '50004', at(200, -300)),
     R('osm', 'Talleres Ibañez Hermanos', None, '50004', at(260, -290)), 'plural + orden, 70 m'),
 (1, R('directorio', 'Peluquería Canina Guau', 'Calle Moncasi 8', '50006', None, '976 555 120'),
     R('maps', 'Guau Peluquería Canina', 'Calle Moncasi 8', '50006', at(400, 800), '+34 976 555 120'), 'telefono igual'),
 (1, R('maps', 'Informática Cierzo', 'Calle Boggiero 15', '50003', at(180, 500), '976 555 130', web='cierzoinformatica.example'),
     R('directorio', 'Cierzo Informática S.L.', 'Calle Boggiero 15', '50003', at(330, 480), '976555130', web='http://www.cierzoinformatica.example/'), 'geocodificado a 150+ m'),
 (1, R('directorio', 'Óptica Visión Clara', 'Calle Antiguo 3', '50001', at(0, 0), '976 555 140', web='opticavisionclara.example'),
     R('maps', 'Óptica Visión Clara', 'Avenida Goya 70', '50006', at(650, 400), '976555140', web='opticavisionclara.example'), 'se mudo: direccion vieja'),
 (1, R('borme', 'MESON DEL CIERZO SOCIEDAD LIMITADA.', 'C/ ALFONSO I, 21', '50003', None),
     R('maps', 'Mesón del Cierzo', 'Calle Alfonso I 21', '50003', at(-190, 90)), 'forma juridica larga'),
 (1, R('osm', 'Carpintería San José', None, '50008', at(-800, -200)),
     R('directorio', 'Carpinteria S. Jose', None, '50008', at(-780, -190)), 'S. = San'),
 (1, R('directorio', 'Asesoría Fiscal Aragón', None, '50002', None, email='info@asesoriafiscal-aragon.example'),
     R('web', 'Asesoría Fiscal Aragón', None, '50002', None, web='https://asesoriafiscal-aragon.example/contacto'), 'dominio del correo'),
 (1, R('directorio', 'Fontanería Aragón 24h', None, '50010', None, '976 555 150'),
     R('maps', 'Fontaneria Aragon 24 horas', None, '50010', at(1000, 1500), '976555150'), 'telefono + cp'),
 (1, R('osm', 'Cafetería Central', 'Plaza España 2', '50001', at(-50, 30), cat='cafeteria'),
     R('directorio', 'Café Central', 'Pza. España, 2', '50001', None, cat='cafeteria'), 'cafe/cafeteria'),
 (1, R('maps', 'Bar Ebro', 'Calle Mayor 28', '50001', at(60, 5), status='CLOSED_PERMANENTLY', fetched='2026-11-10'),
     R('directorio', 'Bar Ebro', 'C/ Mayor 28', '50001', None, '976 555 160', fetched='2024-02-01'), 'cerrado en maps, vivo en directorio viejo'),
 # ---------------- distinta (20)
 (0, R('maps', 'Peluquería Ana', 'Calle Delicias 12', '50009', at(300, -490), cat='peluqueria'),
     R('maps', 'Peluquería Eva', 'Calle Delicias 14', '50009', at(320, -470), cat='peluqueria'), 'vecinos misma calle'),
 (0, R('maps', 'Bar Central', 'Calle Mayor 5', '50001', at(0, 0)),
     R('osm', 'Bar Central', 'Calle Mayor 5', '22001', (42.140, -0.408)), 'mismo nombre y calle, otra ciudad'),
 (0, R('maps', 'Panadería Don Pan', 'Calle Mayor 20', '50001', at(10, 10), '976 555 201', cat='panaderia'),
     R('maps', 'Panadería Don Pan', 'Avda. Madrid 100', '50017', at(-1500, 1100), '976 555 202', cat='panaderia'), 'cadena: otro local 1,9 km'),
 (0, R('maps', 'Supermercados Ebro', 'Calle Coso 100', '50001', at(0, 0), '976 555 210', web='supermercadosebro.example'),
     R('directorio', 'Supermercados Ebro', 'Calle Sagasta 30', '50006', at(500, 300), '976 555 211', web='supermercadosebro.example'), 'franquicia mismo dominio 600 m'),
 (0, R('directorio', 'MUEBLES DELTA SL', 'CALLE ALFONSO I 1', '50003', None, cif='B99887762'),
     R('maps', 'Muebles Delta', 'Calle Duquesa Villahermosa 5', '50009', at(-2000, -1000), cif='B99887762'), 'misma empresa, otro local (hermana)'),
 (0, R('maps', 'Seguros Aurora', 'Calle Coso 5', '50003', at(0, 0), '902 123 456'),
     R('directorio', 'Reparaciones Aurora Hogar', 'Calle Salvador Minguijón 8', '50003', at(1500, 1200), '902 123 456'), 'centralita compartida'),
 (0, R('directorio', 'Bar Pepe', 'Calle Violante de Hungría 3', '50009', None, web='https://www.facebook.com/barpepe'),
     R('directorio', 'Bar Luis', 'Calle Violante de Hungria 7', '50009', None, web='https://www.facebook.com/barluis'), 'redes distintas'),
 (0, R('maps', 'Clínica Dental Norte', 'Calle Sanclemente 9', '50001', at(100, 40), cat='dental'),
     R('maps', 'Gestoría Norte', 'Calle Sanclemente 9', '50001', at(105, 42), cat='gestoria'), 'mismo edificio, otro rubro'),
 (0, R('maps', 'Taller Ruiz', 'Calle Franco y López 4', '50005', at(900, -200), '976 555 220'),
     R('maps', 'Taller Ruiz e Hijos', 'Calle Cadiz 30', '50004', at(-300, 100), '976 555 221'), 'nombres casi iguales, 1,3 km'),
 (0, R('maps', 'Bar Ribera', 'Calle Mayor 28', '50001', at(60, 5), status='CLOSED_PERMANENTLY'),
     R('osm', 'Cervecería Nueva Era', 'Calle Mayor 28', '50001', at(62, 6), fetched='2026-11-01'), 'sucesion en el mismo local'),
 (0, R('borme', 'BAR PEPE SL', 'CALLE PIGNATELLI 12', '50004', None, cif='B44200319'),
     R('web', 'Bar Pepe SL', 'Calle Cervantes 3', '50006', at(600, 400), cif='B71509921'), 'CIF distinto'),
 (0, R('maps', 'Bar Lola', 'Calle Alfonso I 3', '50003', at(0, 0), '976 555 012'),
     R('directorio', 'Cafetería Marina', 'Calle Zurita 4', '50003', at(300, 200), '976 555 021'), 'telefonos casi iguales'),
 (0, R('directorio', 'Bar Lola', None, '50003', None, web='https://barlola.wixsite.com/inicio'),
     R('directorio', 'Bar Luna', None, '50004', None, web='https://barluna.wixsite.com/inicio'), 'misma plataforma de webs'),
 (0, R('maps', 'Casa Pepe', 'Calle Cuarte 4', '50003', at(10, 0), cat='panaderia'),
     R('maps', 'Casa Pepe', 'Calle Cuarte 6', '50003', at(40, 0), cat='zapateria'), 'mismo nombre, otro rubro'),
 (0, R('maps', 'Hostal Pilar', 'Calle Pilar 1', '50003', at(0, 0), cat='alojamiento'),
     R('maps', 'Restaurante Pilar', 'Calle Pilar 1', '50003', at(5, 5), cat='restaurante'), 'mismo local, otro rubro'),
 (0, R('maps', 'Farmacia Mayor', 'Calle Mayor 14', '50001', at(0, 0), cat='farmacia'),
     R('maps', 'Farmacia Mayor', 'Calle Mayor 14', '50300', (41.353, -1.640), cat='farmacia'), 'otra ciudad'),
 (0, R('maps', 'Pizzería Napoli Express', 'Calle Gran Vía 3', '50005', at(0, 0), '902 555 300', web='napoliexpress.example'),
     R('maps', 'Pizzería Napoli Express', 'Calle Sagasta 9', '50006', at(1100, 800), '902 555 300', web='napoliexpress.example'), 'franquicia central'),
 (0, R('maps', 'Taller Gómez', 'Calle Mayor 5', '50001', at(0, 0)),
     R('osm', 'Taller Gómez', 'Calle Mayor 5', '50800', (41.60, -1.10)), 'mismo nombre y calle, 50 km'),
 (0, R('maps', 'Óptica Sol', 'Calle Cuarte 20', '50003', at(0, 0), cat='optica'),
     R('maps', 'Óptica Soler', 'Calle Cuarte 40', '50003', at(150, 20), cat='optica'), 'nombres parecidos, 150 m'),
 (0, R('directorio', 'Bar La Plaza', None, '50001', None),
     R('maps', 'Bar La Plaza', 'Calle Los Pinos 3', '50197', at(8000, 3000)), 'mismo nombre, otro CP'),
]


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def crudo(nombre, fuente="osm", id_fuente=None, **kw):
    """Registro crudo mínimo y válido."""
    _n[0] += 1
    c = {"nombre": nombre, "fuente": fuente, "id_fuente": id_fuente or "%s-%04d" % (fuente, _n[0]),
         "fecha_captura": kw.pop("fecha_captura", HOY), "metodo": kw.pop("metodo", "api")}
    c.update(kw)
    return c


def fusionar(crudos, **kw):
    kw.setdefault("hoy", HOY)
    return fz.fusionar_registros(crudos, **kw)


def por_nombre(res, nombre):
    return [f for f in res["fichas"] if f["nombre"] == nombre]


class EnCarpeta(unittest.TestCase):
    """Cada prueba trabaja en una carpeta de leads temporal (CAZALEADS_DIR)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.viejo = os.environ.get("CAZALEADS_DIR")
        os.environ["CAZALEADS_DIR"] = self.tmp.name
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        if self.viejo is None:
            os.environ.pop("CAZALEADS_DIR", None)
        else:
            os.environ["CAZALEADS_DIR"] = self.viejo
        self.tmp.cleanup()

    def poner_crudo(self, filas, nombre="osm-20261122-100000.jsonl"):
        comun.escribir_jsonl(self.dir / "crudo" / nombre, filas)

    def fichas(self):
        return comun.leer_jsonl(self.dir / "fichas.jsonl")


# ---------------------------------------------------------------------------
# 1. El banco de pares
# ---------------------------------------------------------------------------

class TestBanco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.filas = []
        for lab, a, b, nota in PAIRS:
            ra, rb = fz.construir_rec(copy.deepcopy(a)), fz.construir_rec(copy.deepcopy(b))
            sc, why, fl, ns = fz.puntuar_par(ra, rb)
            cls.filas.append((lab, sc, fz.decidir(sc, fl), nota, fl))

    def test_precision_y_recall_por_pares(self):
        tp = sum(1 for l, s, d, n, f in self.filas if l == 1 and d in ("misma", "probable"))
        fp = sum(1 for l, s, d, n, f in self.filas if l == 0 and d in ("misma", "probable"))
        fn = sum(1 for l, s, d, n, f in self.filas if l == 1 and d == "distinta")
        self.assertEqual((tp, fp, fn), (29, 0, 0))

    def test_dudosas_son_las_esperadas(self):
        dud = [i + 1 for i, f in enumerate(self.filas) if f[2] == "dudosa"]
        # 20: solo nombre + CP; 38: mismo portal otro rubro; 40: sucesión; 49: Sol/Soler; 50: otro CP
        self.assertEqual(dud, [20, 38, 40, 49, 50])

    def test_ningun_falso_positivo_automatico(self):
        for i, (lab, sc, dec, nota, fl) in enumerate(self.filas, 1):
            if lab == 0:
                self.assertNotIn(dec, ("misma", "probable"), "par %d (%s) se uniría solo" % (i, nota))

    def test_trampas_concretas(self):
        d = {i + 1: f for i, f in enumerate(self.filas)}
        self.assertEqual(d[35][2], "distinta")            # misma empresa, otro local: sede
        self.assertIn("hermana_mismo_cif", d[35][4])
        self.assertEqual(d[36][2], "distinta")            # centralita compartida: no es clave
        self.assertEqual(d[41][2], "distinta")            # CIF distinto
        self.assertEqual(d[43][2], "distinta")            # misma plataforma de webs, otro subdominio
        self.assertEqual(d[33][2], "distinta")            # cadena: otro local
        self.assertIn("posible_hermana", d[33][4])
        self.assertEqual(d[3][2], "misma")                # CIF igual
        self.assertEqual(d[24][2], "misma")               # se mudó: mismo teléfono y web

    def test_pipeline_completo_100_registros(self):
        recs, gold = [], {}
        for i, (lab, a, b, nota) in enumerate(PAIRS):
            recs += [copy.deepcopy(a), copy.deepcopy(b)]
            if lab == 1:
                gold[len(recs) - 2] = gold[len(recs) - 1] = i
            else:
                gold[len(recs) - 2], gold[len(recs) - 1] = 1000 + 2 * i, 1001 + 2 * i
        res = fusionar(recs)
        idx = {(c["fuente"], c["id_fuente"]): i for i, c in enumerate(recs)}
        pred = {}
        for ci, m in enumerate(res["clusters"]):
            for x in m:
                r = res["recs"][x]
                pred[idx[(r["fuente"], r["id"])]] = ci
        allp = list(combinations(range(len(recs)), 2))
        tp = sum(1 for a, b in allp if gold[a] == gold[b] and pred[a] == pred[b])
        fp = sum(1 for a, b in allp if gold[a] != gold[b] and pred[a] == pred[b])
        fn = sum(1 for a, b in allp if gold[a] == gold[b] and pred[a] != pred[b])
        verdaderos = {(a, b) for a, b in allp if gold[a] == gold[b]}
        mapa = {(r["fuente"], r["id"]): i for i, r in enumerate(res["recs"])}
        cand = set()
        # recall del bloqueo: todos los pares verdaderos tienen que haber llegado a puntuarse
        agr = res["agrupador"]
        for sc, a, b, dec, fl, why, forz in agr.puntuados:
            ra, rb = res["recs"][a], res["recs"][b]
            cand.add(tuple(sorted((idx[(ra["fuente"], ra["id"])], idx[(rb["fuente"], rb["id"])]))))
        self.assertEqual(len(verdaderos - cand), 0, "el bloqueo pierde pares verdaderos")
        self.assertGreaterEqual(tp / (tp + fp), 0.93)
        self.assertGreaterEqual(tp / (tp + fn), 0.96)
        self.assertEqual(res["informe"]["fichas"], len(res["clusters"]))
        self.assertLess(len(agr.puntuados), len(allp) * 0.2)     # el bloqueo recorta más del 80 %
        self.assertEqual(len(mapa), 100)


# ---------------------------------------------------------------------------
# 2. Normalización
# ---------------------------------------------------------------------------

class TestNormalizacion(unittest.TestCase):
    def test_direcciones(self):
        casos = {
            "C/ Conde de Aranda, nº 8, 1º": ("calle", "conde aranda", "8"),
            "Avda. Alcalde Caballero 23": ("avenida", "alcalde caballero", "23"),
            "Pº Independencia, 12": ("paseo", "independencia", "12"),
            "Carretera de Castellón s/n": ("carretera", "castellon", "sn"),
        }
        for raw, esperado in casos.items():
            self.assertEqual(fz._norm_direccion(raw), esperado, raw)
        self.assertEqual(fz._norm_direccion(""), (None, None, None))

    def test_registro_interno(self):
        r = fz.construir_rec(crudo("Talleres Mecánicos López, S.L.", telefono_1="(+34) 976 55 50 12",
                                   telefono_2="0034 650 555 070", web="https://www.Ejemplo-Bar.example/carta?utm_source=ig#x",
                                   email="Info@Ejemplo-Bar.example", nif="b-12.345.674", cp=" 50 010 "))
        self.assertEqual(r["n"]["core"], "talleres mecanicos lopez")
        self.assertEqual(r["n"]["dist"], "lopez")
        self.assertEqual([t["e164"] for t in r["tels"]], ["+34976555012", "+34650555070"])
        self.assertEqual(r["webs"][0]["dom"], "ejemplo-bar.example")
        self.assertEqual(r["emails"], ["info@ejemplo-bar.example"])
        self.assertEqual(r["n"]["cif"], "B12345674")
        self.assertEqual(r["cp"], "50010")

    def test_centralita_no_es_clave(self):
        r = fz.construir_rec(crudo("Seguros Aurora", telefono_1="902 123 456"))
        self.assertEqual(r["n"]["tels"], set())
        self.assertEqual(r["n"]["tels_todos"], {"+34902123456"})
        self.assertEqual([k for k in fz.claves_bloqueo(r) if k.startswith("tel:")], [])

    def test_redes_y_plataformas(self):
        r = fz.construir_rec(crudo("Bar Pepe", web="https://www.facebook.com/barpepe/"))
        self.assertEqual(r["webs"], [])
        self.assertEqual(r["n"]["socs"], {"facebook/barpepe"})
        w = fz.construir_rec(crudo("Bar Lola", web="https://barlola.wixsite.com/inicio"))
        self.assertEqual(w["n"]["doms"], {"barlola.wixsite.com"})

    def test_correo_propio_sirve_de_dominio_para_comparar_pero_no_como_web(self):
        r = fz.construir_rec(crudo("Asesoría Fiscal", email="info@asesoria.example"))
        self.assertIn("asesoria.example", r["n"]["doms"])
        self.assertEqual(r["webs"], [])
        g = fz.construir_rec(crudo("Fulano", email="fulano@gmail.com"))
        self.assertEqual(g["n"]["doms"], set())

    def test_whatsapp_solo_si_esta_publicado(self):
        movil = fz.construir_rec(crudo("Bar", telefono_1="650 555 070"))
        self.assertEqual(movil["whatsapp"], "")
        publicado = fz.construir_rec(crudo("Bar", telefono_1="650 555 070", extra={"whatsapp": "+34 650 555 070"}))
        self.assertEqual(publicado["whatsapp"], "https://wa.me/34650555070")
        enlace = fz.construir_rec(crudo("Bar", redes={"whatsapp": "https://wa.me/34650555070"}))
        self.assertEqual(enlace["whatsapp"], "https://wa.me/34650555070")

    def test_rubros_gruesos(self):
        self.assertEqual(fz._rubro("amenity=dentist"), "salud")
        self.assertEqual(fz._rubro("spanish_restaurant"), "hosteleria")
        self.assertEqual(fz._rubro("Bar"), "hosteleria")
        self.assertIsNone(fz._rubro("sociedad_recien_constituida"))
        self.assertIsNone(fz._rubro("peluqueria canina"))       # peluquería y mascotas: ambiguo, no puntúa

    def test_crudo_sin_campos_obligatorios_se_descarta(self):
        res = fusionar([{"nombre": "", "fuente": "osm", "id_fuente": "1"}, {"nombre": "X", "fuente": "osm"},
                        crudo("Bar Bueno")])
        self.assertEqual(res["informe"]["registros_descartados"], 2)
        self.assertEqual(len(res["fichas"]), 1)

    def test_mismo_id_de_fuente_se_queda_con_la_captura_mas_reciente(self):
        a = crudo("Bar Viejo", id_fuente="n1", telefono_1="976 555 001", fecha_captura="2026-01-01")
        b = crudo("Bar Nuevo", id_fuente="n1", telefono_1="976 555 002", fecha_captura="2026-11-01")
        res = fusionar([a, b])
        self.assertEqual(len(res["fichas"]), 1)
        self.assertEqual(res["fichas"][0]["nombre"], "Bar Nuevo")
        self.assertEqual(res["fichas"][0]["telefono"], "+34976555002")


# ---------------------------------------------------------------------------
# 3. Agrupación, sedes, cadenas y BORME
# ---------------------------------------------------------------------------

class TestAgrupacion(unittest.TestCase):
    def test_cif_valido_de_los_bancos(self):
        for c in ("B12345674", "B99887762"):
            self.assertIsNotNone(comun.validar_cif(c))

    def test_transitividad_no_encadena_cif_distintos(self):
        a = crudo("Alfa Muebles", "web", "a", telefono_1="976 555 301", nif="B12345674", cp="50001")
        b = crudo("Alfa Muebles", "directorio", "b", telefono_1="976 555 301", cp="50001")
        c = crudo("Alfa Muebles", "osm", "c", telefono_1="976 555 301", nif="B99887762", cp="50001")
        res = fusionar([a, b, c])
        self.assertEqual(len(res["fichas"]), 2, "A~B y B~C no deben unir A con C (CIF distintos)")
        self.assertEqual(len(res["agrupador"].rechazados), 1)
        self.assertTrue(any(d["motivo"] == "conflicto_en_cluster" for d in res["dudosas"]))

    def test_borme_solo_suma_y_su_direccion_es_la_social(self):
        borme = crudo("REFORMAS INTEGRALES BEIRA, S.L.U.", "borme", "b1", direccion="CL GRAN VIA 40", cp="50005",
                      nif="B50112234", es_persona_fisica=False, metodo="api",
                      senales=[{"senal": "constituida_hace_10_dias", "valor": "10", "peso": 9,
                                "evidencia_url": "https://boe.example/x", "fuente": "borme", "fecha": "2026-11-12",
                                "caduca": "2027-01-11"}])
        web = crudo("Reformas Beira", "web", "w1", nif="B50112234", web="https://reformasbeira.example/",
                    direccion="Calle Zurita 4", cp="50003", lat=41.65, lon=-0.88, telefono_1="976 555 400")
        res = fusionar([borme, web])
        self.assertEqual(len(res["fichas"]), 1)
        f = res["fichas"][0]
        self.assertEqual(f["direccion"], "Calle Zurita 4")            # el local, no el domicilio social
        self.assertEqual(f["direccion_social"], "CL GRAN VIA 40")
        self.assertEqual(f["razon_social"], "REFORMAS INTEGRALES BEIRA, S.L.U.")
        self.assertEqual(f["cif"], "B50112234")
        self.assertEqual(f["cp"], "50003")
        self.assertEqual(f["senales"][0]["fuente"], "borme")
        self.assertIs(f["es_persona_fisica"], False)
        self.assertNotIn("borme", [e["fuente"] for e in f["procedencia"]["direccion"]])
        self.assertEqual(f["procedencia"]["direccion_social"][0]["fuente"], "borme")

    def test_borme_no_resta_por_direccion_ni_cp(self):
        borme = fz.construir_rec(crudo("Taller Ruiz SL", "borme", "b", direccion="Calle Lejana 9", cp="50900"))
        local = fz.construir_rec(crudo("Taller Ruiz", "osm", "o", direccion="Calle Cercana 3", cp="50001",
                                       lat=41.65, lon=-0.88))
        sc, why, fl, ns = fz.puntuar_par(borme, local)
        self.assertFalse([w for w in why if w.startswith(("cp!=", "dir#!=", "d"))
                          and not w.startswith("dom") and not w.startswith("dir+")])

    def test_borme_solo_no_pone_direccion_local(self):
        f = fusionar([crudo("Nueva Sociedad SL", "borme", "b", direccion="Calle X 1", cp="40001",
                            municipio="Segovia", nif="B12345674")])["fichas"][0]
        self.assertEqual(f["direccion"], "")
        self.assertEqual(f["direccion_social"], "Calle X 1")
        self.assertEqual(f["municipio"], "Segovia")        # solo como respaldo para filtrar por zona

    def test_sedes_mismo_cif_no_se_fusionan(self):
        a = crudo("Muebles Delta", "directorio", "a", direccion="Calle Alfonso I 1", cp="50003", nif="B99887762")
        b = crudo("Muebles Delta", "osm", "b", direccion="Calle Duquesa Villahermosa 5", cp="50009",
                  lat=41.63, lon=-0.89, nif="B99887762")
        res = fusionar([a, b])
        self.assertEqual(len(res["fichas"]), 2)
        ids = {f["id"] for f in res["fichas"]}
        for f in res["fichas"]:
            self.assertEqual(set(f["sedes_misma_empresa"]), ids - {f["id"]})
            self.assertEqual(f["cif"], "B99887762")

    def test_cadena_marca_posible_hermana_sin_fusionar(self):
        a = crudo("Panadería Don Pan", "osm", "a", direccion="Calle Mayor 20", cp="50001", lat=41.65, lon=-0.88,
                  telefono_1="976 555 201")
        b = crudo("Panadería Don Pan", "osm", "b", direccion="Avda. Madrid 100", cp="50017", lat=41.636, lon=-0.867,
                  telefono_1="976 555 202")
        res = fusionar([a, b])
        self.assertEqual(len(res["fichas"]), 2)
        for f in res["fichas"]:
            self.assertEqual(len(f["posible_hermana"]), 1)
            self.assertNotEqual(f["posible_hermana"][0], f["id"])

    def test_cierre_fresco_gana_al_directorio_viejo(self):
        maps = crudo("Bar Ebro", "maps", "m", direccion="Calle Mayor 28", cp="50001", lat=41.65, lon=-0.88,
                     fecha_captura="2026-11-10", extra={"estado": "permanently_closed"})
        dire = crudo("Bar Ebro", "directorio", "d", direccion="C/ Mayor 28", cp="50001", telefono_1="976 555 160",
                     fecha_captura="2024-02-01", metodo="scrape_estructurado")
        f = fusionar([maps, dire])["fichas"][0]
        self.assertEqual(f["estado_ficha"], "posible_cierre")
        self.assertLessEqual(f["confianza"]["existencia"], 0.3 * 0.8 + 1e-9)

    def test_cierre_viejo_desmentido_por_dato_fresco(self):
        cerr = crudo("Bar Sol", "maps", "m", direccion="Calle Mayor 2", cp="50001", lat=41.65, lon=-0.88,
                     fecha_captura="2026-03-01", extra={"estado": "permanently_closed"})
        vivo = crudo("Bar Sol", "osm", "o", direccion="Calle Mayor 2", cp="50001", lat=41.65, lon=-0.88,
                     fecha_captura="2026-11-20")
        self.assertEqual(fusionar([cerr, vivo])["fichas"][0]["estado_ficha"], "activa")

    def test_disolucion_en_borme_marca_posible_cierre(self):
        s = [{"senal": "disolucion_hace_5_dias", "valor": "5", "peso": 0, "fuente": "borme"}]
        f = fusionar([crudo("Vieja SL", "borme", "b", direccion="Calle A 1", cp="40001", senales=s)])["fichas"][0]
        self.assertEqual(f["estado_ficha"], "posible_cierre")

    def test_caducada_si_la_captura_tiene_mas_de_180_dias(self):
        f = fusionar([crudo("Bar Viejo", fecha_captura="2026-04-01")])["fichas"][0]
        self.assertEqual(f["estado_ficha"], "caducada")
        g = fusionar([crudo("Bar Fresco", fecha_captura="2026-10-01")])["fichas"][0]
        self.assertEqual(g["estado_ficha"], "activa")


# ---------------------------------------------------------------------------
# 4. Confianza y supervivencia por campo
# ---------------------------------------------------------------------------

class TestConfianza(unittest.TestCase):
    def test_noisy_or_entre_familias_y_maximo_dentro(self):
        c, fams = fz.combinar_familias([("a", 0.5), ("a", 0.7), ("b", 0.5)])
        self.assertAlmostEqual(c, 1 - 0.3 * 0.5)
        self.assertEqual(fams, ["a", "b"])

    def test_maps_y_google_places_son_la_misma_familia(self):
        self.assertEqual(fz.FAMILIA["maps"], fz.FAMILIA["google_places"])
        self.assertEqual(fz.FAMILIA["habitissimo"], fz.FAMILIA["hotfrog"])

    def test_confianza_de_evidencia(self):
        hoy = fz.datetime.date(2026, 11, 22)
        base = {"familia": "web", "metodo": "api", "fecha": "2026-11-22", "verif": {}}
        self.assertAlmostEqual(fz.conf_evidencia("telefono", base, hoy), 0.85)
        viejo = dict(base, fecha=(hoy - fz.datetime.timedelta(days=540)).isoformat())
        self.assertAlmostEqual(fz.conf_evidencia("telefono", viejo, hoy), 0.425, places=3)    # vida media 540 d
        self.assertAlmostEqual(fz.conf_evidencia("telefono", dict(base, metodo="regex"), hoy), 0.85 * 0.8)
        self.assertAlmostEqual(fz.conf_evidencia("telefono", dict(base, verif={"tipo": "especial"}), hoy), 0.425)
        self.assertAlmostEqual(fz.conf_evidencia("email", dict(base, verif={"mx": False}), hoy), 0.85 * 0.3)
        sin_fecha = dict(base, fecha="")
        self.assertLess(fz.conf_evidencia("telefono", sin_fecha, hoy), 0.85 * 0.5 + 0.01)   # se supone 730 días
        siglos = dict(base, fecha="1990-01-01")
        self.assertAlmostEqual(fz.conf_evidencia("telefono", siglos, hoy), 0.85 * 0.2)      # suelo del decaimiento
        self.assertEqual(fz.conf_evidencia("telefono", dict(base, familia="borme"), hoy), 0.0)

    def test_dos_familias_que_coinciden_suben_la_confianza(self):
        solo = fusionar([crudo("Bar Luz", "osm", "o", telefono_1="976 555 701", lat=41.65, lon=-0.88)])["fichas"][0]
        a = crudo("Bar Luz", "osm", "o", telefono_1="976 555 701", lat=41.65, lon=-0.88)
        b = crudo("Bar Luz", "directorio", "d", telefono_1="976 555 701", metodo="scrape_estructurado")
        dos = fusionar([a, b])["fichas"][0]
        self.assertGreater(dos["confianza"]["telefono"], solo["confianza"]["telefono"])
        self.assertGreater(dos["confianza"]["existencia"], solo["confianza"]["existencia"])

    def test_telefono_en_conflicto_baja_la_confianza_y_guarda_alternativa(self):
        a = crudo("Bar Luz", "osm", "o", telefono_1="976 555 701", cp="50001", direccion="Calle Sol 4",
                  lat=41.65, lon=-0.88)
        b = crudo("Bar Luz", "directorio", "d", telefono_1="976 555 702", cp="50001", direccion="Calle Sol 4",
                  metodo="scrape_estructurado")
        c = crudo("Bar Luz", "overture", "v", telefono_1="976 555 701", cp="50001", metodo="volcado")
        f = fusionar([a, b, c])["fichas"][0]
        self.assertEqual(f["telefono"], "+34976555701")
        self.assertEqual(f["telefonos"], ["+34976555701", "+34976555702"])
        sin_rival = fusionar([a, c])["fichas"][0]
        self.assertLess(f["confianza"]["telefono"], sin_rival["confianza"]["telefono"])

    def test_confianza_de_ficha_es_existencia_por_identidad_por_datos(self):
        a = crudo("Bar Luz", "osm", "o", telefono_1="976 555 701", lat=41.65, lon=-0.88, cp="50001")
        b = crudo("Bar Luz", "directorio", "d", telefono_1="976 555 701", cp="50001", metodo="scrape_estructurado")
        c = fusionar([a, b])["fichas"][0]["confianza"]
        self.assertAlmostEqual(c["ficha"], round(c["existencia"] * c["identidad"] * c["datos"], 3), places=2)
        self.assertGreater(c["identidad"], 0.8)
        self.assertEqual(c["contacto"], max(c["telefono"], c["email"], c["web"]))

    def test_gana_el_valor_mas_fiable_no_el_mas_reciente_a_ciegas(self):
        web = crudo("Clínica Sol", "web", "w", web="https://clinicasol.example/", telefono_1="976 555 810",
                    direccion="Calle Zurita 4", cp="50003", metodo="scrape_estructurado")
        dire = crudo("Clinica Sol", "directorio", "d", telefono_1="976 555 811", direccion="Calle Zurita 4", cp="50003",
                     metodo="scrape_estructurado")
        f = fusionar([web, dire])["fichas"][0]
        self.assertEqual(f["telefono"], "+34976555810")
        self.assertEqual(f["nombre"], "Clínica Sol")

    def test_procedencia_de_cada_valor_visible(self):
        a = crudo("Bar Luz", "osm", "o", telefono_1="976 555 701", url_fuente="https://www.openstreetmap.org/node/1",
                  web="https://barluz.example/", email="info@barluz.example", direccion="Calle Sol 4", lat=41.65, lon=-0.88)
        f = fusionar([a])["fichas"][0]
        for campo, valor in (("telefono", f["telefono"]), ("web", f["web"]), ("email", f["email"]),
                             ("direccion", f["direccion"]), ("nombre", f["nombre"])):
            self.assertTrue(valor)
            ent = [e for e in f["procedencia"][campo] if e["valor"] == valor]
            self.assertTrue(ent, campo)
            self.assertEqual(set(ent[0]), {"valor", "fuente", "url", "fecha", "metodo", "confianza"})
        self.assertEqual(f["procedencia"]["telefono"][0]["url"], "https://www.openstreetmap.org/node/1")

    def test_nif_invalido_no_se_usa_y_se_cuenta(self):
        res = fusionar([crudo("Bar X", nif="B12345675")])
        self.assertEqual(res["fichas"][0]["cif"], "")
        self.assertEqual(res["informe"]["cif_invalidos_descartados"], 1)

    def test_es_persona_fisica(self):
        pf = fusionar([crudo("Fulano García", "directorio", "a", nif="12345678Z")])["fichas"][0]
        self.assertIs(pf["es_persona_fisica"], True)
        sl = fusionar([crudo("Bar SL", "directorio", "b", nif="B12345674")])["fichas"][0]
        self.assertIs(sl["es_persona_fisica"], False)
        desconocido = fusionar([crudo("Bar Z", "osm", "c")])["fichas"][0]
        self.assertIsNone(desconocido["es_persona_fisica"])
        explicito = fusionar([crudo("Bar W", "directorio", "d", es_persona_fisica=True)])["fichas"][0]
        self.assertIs(explicito["es_persona_fisica"], True)

    def test_decisor_caduca_a_los_365_dias(self):
        d = {"nombre": "Persona Uno", "cargo": "Administrador", "url": "https://boe.example/1"}
        fresco = fusionar([crudo("Alfa SL", "borme", "a", decisor=d, fecha_captura="2026-09-01")])["fichas"][0]
        self.assertEqual(fresco["decisor"]["nombre"], "Persona Uno")
        self.assertEqual(fresco["decisor"]["fuente"], "borme")
        viejo = fusionar([crudo("Beta SL", "borme", "b", decisor=d, fecha_captura="2025-06-01")])["fichas"][0]
        self.assertEqual(viejo["decisor"]["nombre"], "")

    def test_web_agregador_va_a_redes_no_a_web(self):
        f = fusionar([crudo("Bar Pepe", web="https://www.facebook.com/barpepe",
                            redes={"instagram": "https://www.instagram.com/barpepe/"})])["fichas"][0]
        self.assertEqual(f["web"], "")
        self.assertEqual(f["dominio"], "")
        self.assertEqual(f["redes"]["facebook"], "https://www.facebook.com/barpepe")
        self.assertIn("instagram", f["redes"])

    def test_email_estado_inicial(self):
        f = fusionar([crudo("Bar Luz", email="info@barluz.example")])["fichas"][0]
        self.assertEqual(f["email_estado"], "sin-comprobar")
        self.assertEqual(fusionar([crudo("Bar Sin")])["fichas"][0]["email_estado"], "")

    def test_ficha_con_todos_los_campos_del_contrato(self):
        base = comun.ficha_nueva("x")
        f = fusionar([crudo("Bar Luz")])["fichas"][0]
        self.assertEqual([k for k in base if k not in f], [])
        self.assertTrue(f["id"].startswith("cz_") and len(f["id"]) == 13)


# ---------------------------------------------------------------------------
# 5. Ids estables e incremental
# ---------------------------------------------------------------------------

def _conjunto():
    return [
        crudo("Bar Luz", "osm", "o1", telefono_1="976 555 701", direccion="Calle Sol 4", cp="50001", lat=41.65, lon=-0.88),
        crudo("Bar Luz", "directorio", "d1", telefono_1="976 555 701", cp="50001", metodo="scrape_estructurado"),
        crudo("Panadería Horno", "osm", "o2", telefono_1="976 555 702", direccion="Calle Luna 3", cp="50002",
              lat=41.652, lon=-0.881),
        crudo("Farmacia Ruiz", "overture", "v3", telefono_1="976 555 703", web="https://farmaciaruiz.example/", cp="50003",
              metodo="volcado"),
        crudo("Taller Pepe", "directorio", "d4", direccion="Calle Rio 9", cp="50004", metodo="scrape_estructurado"),
    ]


class TestIds(unittest.TestCase):
    def test_ids_iguales_con_el_orden_barajado(self):
        base = fusionar(_conjunto())
        ids = {f["nombre"]: f["id"] for f in base["fichas"]}
        for semilla in range(5):
            c = _conjunto()
            random.Random(semilla).shuffle(c)
            otro = {f["nombre"]: f["id"] for f in fusionar(c)["fichas"]}
            self.assertEqual(ids, otro)
        self.assertEqual(len(set(ids.values())), len(ids))

    def test_ids_se_mantienen_al_anadir_registros_y_cambiar_datos(self):
        c = _conjunto()
        primera = fusionar(c)
        ids = {f["nombre"]: f["id"] for f in primera["fichas"]}
        c2 = copy.deepcopy(c)
        c2[2]["telefono_1"] = "976 555 799"           # el teléfono de la panadería cambia
        c2[2]["direccion"] = "Calle Luna 5"
        c2.append(crudo("Zapatería Nueva", "osm", "o9", telefono_1="976 555 709", cp="50009"))
        c2.append(crudo("Panadería Horno", "overture", "v2", direccion="Calle Luna 5", cp="50002", lat=41.652,
                        lon=-0.881, metodo="volcado"))
        segunda = fusionar(c2, fichas_previas=primera["fichas"])
        nuevos = {f["nombre"]: f["id"] for f in segunda["fichas"]}
        for nombre, fid in ids.items():
            self.assertEqual(nuevos[nombre], fid, nombre)
        self.assertEqual(len(segunda["fichas"]), len(ids) + 1)
        self.assertEqual(segunda["informe"]["fichas_nuevas"], 1)

    def test_con_todos_los_id_de_fuente_nuevos_el_id_se_hereda_por_claves(self):
        c = _conjunto()
        primera = fusionar(c)
        ids = {f["nombre"]: f["id"] for f in primera["fichas"]}
        c2 = copy.deepcopy(c)
        for x in c2:
            x["id_fuente"] = "otro-" + x["id_fuente"]
        segunda = fusionar(c2, fichas_previas=primera["fichas"])
        heredados = sum(1 for f in segunda["fichas"] if ids.get(f["nombre"]) == f["id"])
        self.assertGreaterEqual(heredados, 4)         # peor caso: las de teléfono, web o dirección
        self.assertEqual(len(segunda["fichas"]), 4)

    def test_dos_ids_viejos_que_ahora_son_el_mismo_negocio_se_absorben(self):
        a = crudo("Taller Rapid", "osm", "a", telefono_1="976 555 901", cp="50001")
        c = crudo("Taller Rapid", "directorio", "c", telefono_1="976 555 902", cp="50001", metodo="scrape_estructurado")
        primera = fusionar([a, c])
        self.assertEqual(len(primera["fichas"]), 2)
        viejos = {f["id"] for f in primera["fichas"]}
        puente = crudo("Taller Rapid", "overture", "b", telefono_1="976 555 901", telefono_2="976 555 902", cp="50001",
                       metodo="volcado")
        segunda = fusionar([a, c, puente], fichas_previas=primera["fichas"])
        self.assertEqual(len(segunda["fichas"]), 1)
        f = segunda["fichas"][0]
        self.assertIn(f["id"], viejos)
        self.assertEqual(set(f["ids_anteriores"]), viejos - {f["id"]})
        self.assertEqual(segunda["informe"]["ids_absorbidos"], 1)
        self.assertEqual(len(f["telefonos"]), 2)

    def test_dos_clusters_de_una_ejecucion_nunca_comparten_id(self):
        # dos negocios con el mismo dominio de cadena: la clave compartida no vota
        a = crudo("Super Uno", "osm", "a", web="https://cadena.example/", cp="50001", telefono_1="976 555 011")
        b = crudo("Super Dos", "osm", "b", web="https://cadena.example/", cp="50009", telefono_1="976 555 012",
                  lat=41.7, lon=-0.8)
        res = fusionar([a, b])
        self.assertEqual(len({f["id"] for f in res["fichas"]}), len(res["fichas"]))


class TestIncremental(EnCarpeta):
    def test_conserva_los_campos_de_otros_modulos(self):
        self.poner_crudo([crudo("Bar Luz", "osm", "o1", telefono_1="976 555 701", direccion="Calle Sol 4", cp="50001",
                                email="info@barluz.example", lat=41.65, lon=-0.88)])
        self.assertEqual(fz.ejecutar(hoy=HOY)["fichas"], 1)
        f = self.fichas()[0]
        # otros módulos escriben en la ficha
        f.update({"puntuacion": 77, "razones": ["sin_web"], "canal": "visita", "canal_motivo": "a 200 m",
                  "canales_alternativos": ["llamada"], "avisos_legales": ["RGPD"], "distancia_km": 0.2,
                  "min_andando": 3, "email_estado": "valido-smtp", "auditoria_web": {"http": 200},
                  "estado_pipeline": "CONTACTADO", "no_contactar": False})
        f["procedencia"]["telefono"].append({"valor": "+34976555999", "fuente": "web", "url": "https://barluz.example/",
                                              "fecha": "2026-11-20", "metodo": "regex", "confianza": 0.68})
        f["senales"].append({"senal": "web_antigua", "valor": "2011", "peso": 6, "evidencia_url": "https://barluz.example/",
                             "fuente": "web", "fecha": "2026-11-20", "caduca": "2027-02-01"})
        comun.guardar_fichas([f])
        inf = fz.ejecutar(hoy=HOY)
        g = self.fichas()[0]
        self.assertEqual(g["id"], f["id"])
        for k in ("puntuacion", "razones", "canal", "canal_motivo", "canales_alternativos", "avisos_legales",
                  "distancia_km", "min_andando", "auditoria_web", "estado_pipeline"):
            self.assertEqual(g[k], f[k], k)
        self.assertEqual(g["email_estado"], "valido-smtp")           # el mismo email: se conserva la verificación
        self.assertIn("+34976555999", g["telefonos"])                # lo que descubrió el módulo web sigue
        self.assertIn("web", g["fuentes"])
        self.assertEqual([s["senal"] for s in g["senales"]], ["web_antigua"])
        self.assertEqual(inf["fichas_cambiadas"], 1)           # ahora lista el teléfono que halló el módulo web
        inf2 = fz.ejecutar(hoy="2026-11-30")                   # y a partir de ahí no cambia nada
        self.assertEqual(inf2["fichas_sin_cambios"], 1)
        self.assertEqual(self.fichas()[0]["fecha_actualizacion"], HOY)

    def test_redes_anotadas_por_web_como_diccionario_no_rompen_la_segunda_pasada(self):
        # web.py anota procedencia.redes con valor {red: url}; refusionar no debe fallar (KeyError)
        self.poner_crudo([crudo("Bar Luz", "osm", "o1", telefono_1="976 555 701", direccion="Calle Sol 4", cp="50001")])
        fz.ejecutar(hoy=HOY)
        f = self.fichas()[0]
        f["procedencia"]["redes"] = [{"valor": {"facebook": "https://www.facebook.com/barluz"}, "fuente": "web",
                                      "url": "https://barluz.example/", "fecha": "2026-11-20",
                                      "metodo": "scrape_estructurado", "confianza": 0.8}]
        f["redes"] = {"facebook": "https://www.facebook.com/barluz"}
        comun.guardar_fichas([f])
        fz.ejecutar(hoy=HOY)
        self.assertEqual(self.fichas()[0]["redes"], {"facebook": "https://www.facebook.com/barluz"})

    def test_telefono_especial_unico_no_es_el_principal(self):
        self.poner_crudo([crudo("Seguros Sol", "osm", "o1", telefono_1="902 53 09 54", direccion="Calle Sol 4", cp="50001")])
        fz.ejecutar(hoy=HOY)
        f = self.fichas()[0]
        self.assertEqual((f["telefono"], f["telefono_tipo"]), ("", ""))
        self.assertEqual(f["telefonos"], ["+34902530954"])

    def test_email_nuevo_pierde_la_verificacion_vieja(self):
        self.poner_crudo([crudo("Bar Luz", "osm", "o1", email="info@barluz.example", cp="50001")])
        fz.ejecutar(hoy=HOY)
        f = self.fichas()[0]
        f["email_estado"] = "valido-smtp"
        comun.guardar_fichas([f])
        self.poner_crudo([crudo("Bar Luz", "osm", "o1", email="hola@otro.example", cp="50001", fecha_captura="2026-11-23")],
                         "osm-20261123-100000.jsonl")
        fz.ejecutar(hoy="2026-11-23")
        g = self.fichas()[0]
        self.assertEqual(g["email"], "hola@otro.example")
        self.assertEqual(g["email_estado"], "sin-comprobar")

    def test_fichas_sin_crudo_se_dejan_tal_cual(self):
        manual = comun.ficha_nueva("Cliente Importado")
        manual["id"] = "cz_importado1"
        manual["telefono"] = "+34976555000"
        manual["canal"] = "visita"
        comun.guardar_fichas([manual])
        self.poner_crudo([crudo("Bar Luz", "osm", "o1", telefono_1="976 555 701", cp="50001")])
        inf = fz.ejecutar(hoy=HOY)
        fichas = {f["nombre"]: f for f in self.fichas()}
        self.assertEqual(fichas["Cliente Importado"], manual)
        self.assertEqual(inf["fichas"], 2)
        self.assertEqual(inf["fichas_sin_crudo"], 1)

    def test_ficha_importada_enlaza_con_el_crudo_y_conserva_id(self):
        manual = comun.ficha_nueva("Bar Luz")
        manual.update({"id": "cz_importado2", "telefono": "+34976555701", "telefonos": ["+34976555701"], "cp": "50001",
                       "canal": "llamada"})
        comun.guardar_fichas([manual])
        self.poner_crudo([crudo("Bar Luz", "osm", "o1", telefono_1="976 555 701", cp="50001")])
        fz.ejecutar(hoy=HOY)
        fs = self.fichas()
        self.assertEqual(len(fs), 1)
        self.assertEqual(fs[0]["id"], "cz_importado2")
        self.assertEqual(fs[0]["canal"], "llamada")
        self.assertEqual(fs[0]["ids_fuente"], ["osm/o1"])

    def test_geo_rellena_coordenadas_y_la_fusion_no_las_borra(self):
        self.poner_crudo([crudo("Bar Luz", "directorio", "d1", telefono_1="976 555 701", cp="50001",
                                metodo="scrape_estructurado")])
        fz.ejecutar(hoy=HOY)
        f = self.fichas()[0]
        f["lat"], f["lon"] = 41.65, -0.88
        comun.guardar_fichas([f])
        fz.ejecutar(hoy=HOY)
        g = self.fichas()[0]
        self.assertEqual((g["lat"], g["lon"]), (41.65, -0.88))


# ---------------------------------------------------------------------------
# 6. Cola humana
# ---------------------------------------------------------------------------

class TestDudosas(EnCarpeta):
    def _par_dudoso(self):
        return [crudo("Clínica Veterinaria Huellas", "directorio", "d", telefono_1="976 555 110", cp="50007",
                      metodo="scrape_estructurado"),
                crudo("Clinica Veterinaria Huellas SL", "web", "w", web="https://huellasvet.example/", cp="50007",
                      metodo="scrape_estructurado")]

    def test_dudosa_no_se_fusiona_y_va_a_la_cola(self):
        self.poner_crudo(self._par_dudoso())
        inf = fz.ejecutar(hoy=HOY)
        self.assertEqual((inf["fichas"], inf["dudosas"]), (2, 1))
        cola = comun.leer_jsonl(self.dir / "dudosas.jsonl")
        self.assertEqual(len(cola), 1)
        d = cola[0]
        self.assertEqual((d["estado"], d["decision"], d["motivo"]), ("pendiente", "", "dudosa"))
        self.assertEqual(d["clave"], "directorio/d|web/w")
        self.assertEqual({d["a"]["fuente"], d["b"]["fuente"]}, {"directorio", "web"})
        self.assertGreater(d["puntuacion"], 2)
        self.assertLess(d["puntuacion"], 5)
        self.assertTrue(d["razones"])

    def test_decision_misma_se_respeta_y_se_conserva(self):
        self.poner_crudo(self._par_dudoso())
        fz.ejecutar(hoy=HOY)
        cola = comun.leer_jsonl(self.dir / "dudosas.jsonl")
        cola[0]["decision"] = "misma"
        comun.escribir_jsonl(self.dir / "dudosas.jsonl", cola)
        inf = fz.ejecutar(hoy=HOY)
        self.assertEqual(inf["fichas"], 1)
        self.assertEqual(inf["dudosas"], 0)
        self.assertEqual(inf["dudosas_resueltas_antes"], 1)
        f = self.fichas()[0]
        self.assertEqual(f["enlace"], "misma")
        self.assertEqual(f["web"], comun.norm_url("https://huellasvet.example/"))
        cola = comun.leer_jsonl(self.dir / "dudosas.jsonl")
        self.assertEqual([(d["estado"], d["decision"]) for d in cola], [("resuelta", "misma")])
        fz.ejecutar(hoy=HOY)                                   # y se mantiene en la siguiente
        self.assertEqual(len(self.fichas()), 1)

    def test_decision_distinta_bloquea_aunque_el_motor_dudara(self):
        self.poner_crudo(self._par_dudoso())
        fz.ejecutar(hoy=HOY)
        cola = comun.leer_jsonl(self.dir / "dudosas.jsonl")
        cola[0]["decision"] = "distinta"
        comun.escribir_jsonl(self.dir / "dudosas.jsonl", cola)
        inf = fz.ejecutar(hoy=HOY)
        self.assertEqual((inf["fichas"], inf["dudosas"]), (2, 0))

    def test_decision_misma_une_aunque_haya_un_cif_distinto_en_el_cruce(self):
        # una decisión humana pesa más que la comprobación cruzada
        a = crudo("Alfa Muebles", "web", "a", nif="B12345674", cp="50001", telefono_1="976 555 301")
        c = crudo("Alfa Muebles", "osm", "c", nif="B99887762", cp="50001", telefono_1="976 555 301")
        res = fusionar([a, c], dudosas_previas=[{"clave": "osm/c|web/a", "decision": "misma"}])
        self.assertEqual(len(res["fichas"]), 1)

    def test_pendientes_no_cambian_de_fecha_entre_ejecuciones(self):
        self.poner_crudo(self._par_dudoso())
        fz.ejecutar(hoy=HOY)
        a = (self.dir / "dudosas.jsonl").read_text()
        fz.ejecutar(hoy=HOY)
        self.assertEqual(a, (self.dir / "dudosas.jsonl").read_text())


# ---------------------------------------------------------------------------
# 7. Exclusión y tope por marca
# ---------------------------------------------------------------------------

class TestExclusionYTope(EnCarpeta):
    def _negocios(self):
        return [
            crudo("Alfa SL", "web", "a", nif="B12345674", cp="50001"),
            crudo("Bar Beta", "osm", "b", telefono_1="976 555 222", cp="50002"),
            crudo("Gamma Dental", "osm", "c", web="https://www.gammadental.example/", email="info@gammadental.example",
                  cp="50003"),
            crudo("Hotel Delta, S.L.", "osm", "d", cp="50004"),
            crudo("Epsilon", "osm", "e", telefono_1="976 555 333", cp="50005"),
        ]

    def _csv(self, filas):
        comun.escribir_csv(self.dir / "exclusion.csv", filas, ["tipo", "valor", "motivo", "fecha"])

    def test_exclusion_marca_pero_no_borra(self):
        self.poner_crudo(self._negocios())
        self._csv([{"tipo": "nif", "valor": "b-12.345.674", "motivo": "lo pidió", "fecha": "2026-11-01"},
                   {"tipo": "telefono", "valor": "976 55 52 22", "motivo": "Robinson", "fecha": "2026-11-02"},
                   {"tipo": "dominio", "valor": "https://gammadental.example/x", "motivo": "baja", "fecha": "2026-11-03"},
                   {"tipo": "nombre", "valor": "hotel delta sociedad limitada", "motivo": "cliente", "fecha": ""}])
        inf = fz.ejecutar(hoy=HOY)
        self.assertEqual(inf["fichas"], 5)
        self.assertEqual(inf["no_contactar"], 4)
        fs = {f["nombre"]: f for f in self.fichas()}
        self.assertTrue(fs["Alfa SL"]["no_contactar"])
        self.assertIn("nif", fs["Alfa SL"]["no_contactar_motivo"])
        self.assertIn("lo pidió", fs["Alfa SL"]["no_contactar_motivo"])
        self.assertTrue(fs["Bar Beta"]["no_contactar"])
        self.assertTrue(fs["Gamma Dental"]["no_contactar"])
        self.assertTrue(fs["Hotel Delta, S.L."]["no_contactar"])
        self.assertFalse(fs["Epsilon"]["no_contactar"])
        self.assertEqual(fs["Epsilon"]["no_contactar_motivo"], "")

    def test_exclusion_por_dominio_del_email_si_no_es_gratuito(self):
        self.poner_crudo([crudo("Bar Gmail", "osm", "g", email="juan@gmail.com", cp="50001"),
                          crudo("Bar Propio", "osm", "p", email="info@propio.example", cp="50002")])
        self._csv([{"tipo": "dominio", "valor": "propio.example", "motivo": "x", "fecha": ""},
                   {"tipo": "dominio", "valor": "gmail.com", "motivo": "no debe valer", "fecha": ""}])
        fz.ejecutar(hoy=HOY)
        fs = {f["nombre"]: f for f in self.fichas()}
        self.assertTrue(fs["Bar Propio"]["no_contactar"])
        self.assertFalse(fs["Bar Gmail"]["no_contactar"])

    def test_quitar_la_entrada_levanta_la_marca_pero_no_la_manual(self):
        self.poner_crudo(self._negocios())
        self._csv([{"tipo": "telefono", "valor": "976555222", "motivo": "x", "fecha": ""}])
        fz.ejecutar(hoy=HOY)
        fs = self.fichas()
        for f in fs:
            if f["nombre"] == "Epsilon":
                f["no_contactar"], f["no_contactar_motivo"] = True, "pidió que no le llamen (a mano)"
        comun.guardar_fichas(fs)
        self._csv([])
        fz.ejecutar(hoy=HOY)
        fs = {f["nombre"]: f for f in self.fichas()}
        self.assertFalse(fs["Bar Beta"]["no_contactar"])
        self.assertTrue(fs["Epsilon"]["no_contactar"])
        self.assertIn("a mano", fs["Epsilon"]["no_contactar_motivo"])

    def test_exclusion_se_aplica_tambien_a_fichas_sin_crudo(self):
        manual = comun.ficha_nueva("Cliente")
        manual.update({"id": "cz_man", "telefono": "+34976555444", "telefonos": ["+34976555444"]})
        comun.guardar_fichas([manual])
        self.poner_crudo([crudo("Otro", "osm", "o", cp="50001")])
        self._csv([{"tipo": "telefono", "valor": "976555444", "motivo": "x", "fecha": ""}])
        fz.ejecutar(hoy=HOY)
        self.assertTrue({f["nombre"]: f for f in self.fichas()}["Cliente"]["no_contactar"])


    def test_exclusion_por_email_exacto_no_excluye_todo_el_dominio(self):
        self.poner_crudo([crudo("Bar Uno", "osm", "u", email="juan@empresa.example", cp="50001"),
                          crudo("Bar Dos", "osm", "d", email="otra@empresa.example", cp="50002")])
        self._csv([{"tipo": "email", "valor": "Juan@Empresa.example", "motivo": "baja", "fecha": ""}])
        fz.ejecutar(hoy=HOY)
        fs = {f["nombre"]: f for f in self.fichas()}
        self.assertTrue(fs["Bar Uno"]["no_contactar"])
        self.assertFalse(fs["Bar Dos"]["no_contactar"])

    def test_ficha_absorbida_no_pierde_su_no_contactar(self):
        a = crudo("Taller Rapid", "osm", "a", telefono_1="976 555 901", cp="50001")
        c = crudo("Taller Rapid", "directorio", "c", telefono_1="976 555 902", cp="50001", metodo="scrape_estructurado")
        primera = fusionar([a, c])["fichas"]
        for f in primera:
            if f["ids_fuente"] == ["directorio/c"]:
                f["no_contactar"], f["no_contactar_motivo"] = True, "lo pidió por teléfono"
        puente = crudo("Taller Rapid", "overture", "b", telefono_1="976 555 901", telefono_2="976 555 902", cp="50001",
                       metodo="volcado")
        res = fusionar([a, c, puente], fichas_previas=primera)
        self.assertEqual(len(res["fichas"]), 1)
        self.assertTrue(res["fichas"][0]["no_contactar"])
        self.assertIn("teléfono", res["fichas"][0]["no_contactar_motivo"])

    def test_fichas_sin_id_no_se_borran(self):
        raro = comun.ficha_nueva("Sin id")
        res = fusionar([crudo("Bar Luz")], fichas_previas=[raro])
        self.assertEqual(sorted(f["nombre"] for f in res["fichas"]), ["Bar Luz", "Sin id"])

    def test_fecha_de_alta_es_la_de_la_ejecucion_y_no_cambia(self):
        f = fusionar([crudo("Bar Luz")], hoy="2026-11-22")["fichas"][0]
        self.assertEqual((f["fecha_alta"], f["fecha_actualizacion"]), ("2026-11-22", "2026-11-22"))
        g = fusionar([crudo("Bar Luz")], fichas_previas=[f], hoy="2026-12-30")["fichas"][0]
        self.assertEqual(g["fecha_alta"], "2026-11-22")

    def _cadena(self, n=5):
        return [crudo("Pan Dorado %d" % i, "osm", "pd%d" % i, telefono_1="976 55%d 000" % (5 + i),
                      direccion="Calle %d" % i, cp="5000%d" % i, lat=41.6 + i * 0.01, lon=-0.9,
                      extra={"marca": "Pan Dorado", "cadena": True}) for i in range(n)]

    def _negocio_md(self, tope):
        (self.dir / "negocio.md").write_text("# Mi negocio\n\n```json\n" + json.dumps({"tope_por_marca": tope}) + "\n```\n",
                                              encoding="utf-8")

    def test_tope_por_marca_marca_y_no_borra(self):
        self.poner_crudo(self._cadena(5) + [crudo("Bar Solo", "osm", "s", telefono_1="976 555 888", cp="50099")])
        self._negocio_md(3)
        inf = fz.ejecutar(hoy=HOY)
        self.assertEqual(inf["fichas"], 6)
        self.assertEqual(inf["sobre_tope_marca"], 2)
        self.assertEqual(inf["tope_por_marca"], 3)
        fs = self.fichas()
        cadena = [f for f in fs if f["nombre"].startswith("Pan Dorado")]
        self.assertEqual(len(cadena), 5)
        self.assertEqual(sum(1 for f in cadena if f["sobre_tope_marca"]), 2)
        self.assertTrue(all(f["marca"] for f in cadena))
        solo = [f for f in fs if f["nombre"] == "Bar Solo"][0]
        self.assertNotIn("sobre_tope_marca", solo)
        # estable entre ejecuciones
        antes = sorted((f["id"], f["sobre_tope_marca"]) for f in cadena)
        fz.ejecutar(hoy=HOY)
        despues = sorted((f["id"], f["sobre_tope_marca"]) for f in self.fichas() if f["nombre"].startswith("Pan Dorado"))
        self.assertEqual(antes, despues)

    def test_sin_tope_nadie_se_marca_y_al_quitarlo_se_levanta(self):
        self.poner_crudo(self._cadena(4))
        fz.ejecutar(hoy=HOY)
        self.assertEqual(sum(1 for f in self.fichas() if f.get("sobre_tope_marca")), 0)
        self._negocio_md(2)
        fz.ejecutar(hoy=HOY)
        self.assertEqual(sum(1 for f in self.fichas() if f.get("sobre_tope_marca")), 2)
        self._negocio_md(10)
        fz.ejecutar(hoy=HOY)
        self.assertEqual(sum(1 for f in self.fichas() if f.get("sobre_tope_marca")), 0)

    def test_mismo_dominio_propio_cuenta_como_misma_marca(self):
        rs = [crudo("Super %s" % x, "osm", "s" + x, web="https://supers.example/", cp="5000%d" % i,
                    telefono_1="976 556 00%d" % i, lat=41.6 + i * 0.02, lon=-0.9) for i, x in enumerate("ABCD")]
        res = fusionar(rs, negocio={"tope_por_marca": 3})
        self.assertEqual(res["informe"]["sobre_tope_marca"], 1)


# ---------------------------------------------------------------------------
# 8. Crudo real (Segovia)
# ---------------------------------------------------------------------------

class TestCrudoReal(EnCarpeta):
    def setUp(self):
        super().setUp()
        self.filas = comun.leer_jsonl(DATOS / "crudo_segovia.jsonl")

    def test_fixture_es_real_y_variado(self):
        self.assertGreaterEqual(len(self.filas), 60)
        self.assertEqual({f["fuente"] for f in self.filas}, {"osm", "overture", "hotfrog"})

    def test_fusion_del_crudo_real(self):
        res = fusionar(self.filas)
        inf = res["informe"]
        self.assertEqual(inf["registros_crudos"], 63)
        self.assertEqual(inf["fichas"], 45)
        self.assertEqual(inf["fusionadas"], 63 - 45)
        self.assertEqual(inf["fichas"] + inf["fusionadas"], inf["registros_crudos"])
        self.assertEqual(inf["enlace_misma"] + inf["enlace_probable"], inf["fichas_con_varios_registros"])
        self.assertGreater(inf["dudosas"], 0)
        self.assertEqual(set(inf["cobertura_por_fuente"]), {"osm", "overture", "hotfrog"})
        for fuente, v in inf["cobertura_por_fuente"].items():
            self.assertEqual(v["registros"], sum(1 for c in self.filas if c["fuente"] == fuente))
            self.assertLessEqual(v["solo_esta_fuente"], v["fichas"])

    def test_osm_y_overture_del_mismo_restaurante_se_unen(self):
        res = fusionar(self.filas)
        la_panera = por_nombre(res, "La Panera")
        self.assertEqual(len(la_panera), 1)
        f = la_panera[0]
        self.assertEqual(sorted(f["fuentes"]), ["osm", "overture"])
        self.assertEqual(f["enlace"], "misma")
        self.assertIn("Restaurante La Panera", f["alias"])

    def test_el_edificio_compartido_no_une_iglesias_con_churrerias(self):
        res = fusionar(self.filas)
        for f in res["fichas"]:
            nombres = " ".join([f["nombre"]] + f["alias"]).lower()
            self.assertFalse("churreria" in nombres and "iglesia" in nombres, nombres)

    def test_cada_dato_tiene_procedencia(self):
        for f in fusionar(self.filas)["fichas"]:
            for campo in ("telefono", "email", "web", "direccion", "nombre"):
                if f[campo]:
                    self.assertTrue([e for e in f["procedencia"].get(campo, []) if e["valor"] == f[campo]],
                                    "%s sin procedencia en %s" % (campo, f["nombre"]))
            if f["telefono"]:
                self.assertRegex(f["telefono"], r"^\+\d{9,15}$")
            self.assertTrue(0 <= f["confianza"]["ficha"] <= 1)
            self.assertEqual(f["fuentes"], sorted(set(i.split("/")[0] for i in f["ids_fuente"])))

    def test_ejecutar_es_idempotente_y_escribe_ficheros(self):
        self.poner_crudo([c for c in self.filas if c["fuente"] == "osm"], "osm-20261122-100000.jsonl")
        self.poner_crudo([c for c in self.filas if c["fuente"] == "overture"], "overture-20261122-100100.jsonl")
        self.poner_crudo([c for c in self.filas if c["fuente"] == "hotfrog"], "hotfrog-20261122-100200.jsonl")
        inf = fz.ejecutar(hoy=HOY)
        self.assertTrue(inf["ok"] and inf["escrito"])
        self.assertEqual(inf["ficheros_crudo"], 3)
        a = (self.dir / "fichas.jsonl").read_bytes()
        b = (self.dir / "dudosas.jsonl").read_bytes()
        inf2 = fz.ejecutar(hoy=HOY)
        self.assertEqual(inf2["fichas_nuevas"], 0)
        self.assertEqual(inf2["fichas_sin_cambios"], inf["fichas"])
        self.assertEqual(a, (self.dir / "fichas.jsonl").read_bytes())
        self.assertEqual(b, (self.dir / "dudosas.jsonl").read_bytes())
        intentos = comun.leer_jsonl(self.dir / "intentos.jsonl")
        self.assertEqual([i["etapa"] for i in intentos], ["fusionar", "fusionar"])

    def test_cobertura_por_campo_cuadra(self):
        inf = fusionar(self.filas)["informe"]
        n = inf["fichas"]
        for campo, v in inf["cobertura_por_campo"].items():
            self.assertLessEqual(v["n"], n, campo)
            self.assertAlmostEqual(v["pct"], round(100.0 * v["n"] / n, 1), places=1)
        self.assertGreaterEqual(inf["cobertura_por_campo"]["coordenadas"]["n"], 40)       # OSM y Overture traen coordenadas


# ---------------------------------------------------------------------------
# 9. CLI
# ---------------------------------------------------------------------------

class TestCLI(EnCarpeta):
    def _correr(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = fz.main(list(args))
        return rc, buf.getvalue()

    def test_sin_crudo_dice_que_hacer_y_sale_con_1(self):
        rc, out = self._correr()
        self.assertEqual(rc, 1)
        self.assertIn("cz buscar", out)
        self.assertFalse((self.dir / "fichas.jsonl").exists())

    def test_simular_no_escribe(self):
        self.poner_crudo(_conjunto())
        rc, out = self._correr("--simular")
        self.assertEqual(rc, 0)
        self.assertIn("SIMULACIÓN", out)
        self.assertFalse((self.dir / "fichas.jsonl").exists())
        self.assertFalse((self.dir / "dudosas.jsonl").exists())

    def test_salida_json_y_texto(self):
        self.poner_crudo(_conjunto())
        rc, out = self._correr("--json")
        d = json.loads(out)
        self.assertEqual((rc, d["fichas"], d["fusionadas"]), (0, 4, 1))
        self.assertIn("cobertura_por_campo", d)
        rc, out = self._correr()
        self.assertIn("Fichas: 4", out)
        self.assertIn("Cobertura por fuente", out)
        self.assertIn("osm", out)

    def test_patron_de_ficheros_de_crudo(self):
        self.poner_crudo([crudo("Solo Osm", "osm", "a")], "osm-20261122-100000.jsonl")
        self.poner_crudo([crudo("Solo Overture", "overture", "b")], "overture-20261122-100000.jsonl")
        rc, out = self._correr("--crudo", "osm-*.jsonl", "--json")
        self.assertEqual(json.loads(out)["registros_crudos"], 1)
        self.assertEqual([f["nombre"] for f in self.fichas()], ["Solo Osm"])

    def test_patron_con_ruta_absoluta(self):
        self.poner_crudo([crudo("Solo Osm", "osm", "a")], "osm-20261122-100000.jsonl")
        otro = self.dir / "fuera.jsonl"
        comun.escribir_jsonl(otro, [crudo("Fuera", "manual", "z")])
        rc, out = self._correr("--crudo", str(otro), "--json")
        self.assertEqual(json.loads(out)["registros_crudos"], 1)
        self.assertEqual([f["nombre"] for f in self.fichas()], ["Fuera"])

    def test_registrar_anade_la_orden_fusionar(self):
        import argparse
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="orden")
        fz.registrar(sub)
        args = p.parse_args(["fusionar", "--simular", "--json"])
        self.assertTrue(args.simular and args.json)
        self.assertIs(args.func, fz.cmd_fusionar)

    def test_filas_rotas_en_el_crudo_no_tumban_la_fusion(self):
        carpeta = self.dir / "crudo"
        carpeta.mkdir()
        (carpeta / "osm-20261122-100000.jsonl").write_text(
            json.dumps(crudo("Bar Bueno", "osm", "a")) + "\n{esto no es json\n[1, 2]\n"
            + json.dumps({"nombre": "Sin fuente"}) + "\n", encoding="utf-8")
        rc, out = self._correr("--json")
        d = json.loads(out)
        self.assertEqual((rc, d["fichas"], d["registros_descartados"]), (0, 1, 1))


if __name__ == "__main__":
    unittest.main()
