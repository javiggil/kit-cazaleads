"""Pruebas de fuentes/internacional.py (NO, FI, FR, PL, BR y las que piden clave), sin red:
respuestas reales recortadas y anonimizadas en tests/datos/internacional/ y comun.http_get simulado.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_internacional -v
"""
import copy
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "fuentes"))
import comun  # noqa: E402
import internacional as i  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "internacional"


def cargar(n):
    return json.loads((DATOS / n).read_text(encoding="utf-8"))


def resp(obj, status=200, url="https://x"):
    texto = obj if isinstance(obj, str) else json.dumps(obj)
    return comun.Respuesta(ok=200 <= status < 300, status=status, texto=texto, url=url,
                           muro=comun.es_muro(texto, status) or status == 429)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("CAZALEADS_DIR")
        os.environ["CAZALEADS_DIR"] = self.tmp.name
        self.entorno = {k: os.environ.pop(k, None) for k in (
            "COMPANIES_HOUSE_API_KEY", "DENUE_TOKEN", "CVR_USUARIO", "CVR_CLAVE", "KVK_API_KEY")}

    def tearDown(self):
        for k, v in self.entorno.items():
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, None)
        if self.old is None:
            os.environ.pop("CAZALEADS_DIR", None)
        else:
            os.environ["CAZALEADS_DIR"] = self.old
        self.tmp.cleanup()

    def intentos(self):
        return comun.leer_jsonl(comun.ruta("intentos.jsonl"))

    def buscar(self, fuente, consulta, falso):
        with mock.patch.object(comun, "http_get", falso):
            return list(i.FUENTES[fuente]["buscar"](consulta))


# --------------------------------------------------------------------------------------------------
class TestTabla(Base):
    def test_meta_cumple_el_contrato(self):
        for fid, f in i.FUENTES.items():
            m = f["META"]
            self.assertEqual(m["id"], fid)
            for k in ("nombre", "familia", "paises", "da", "coste", "requiere", "por_defecto", "licencia",
                      "atribucion", "condiciones", "estado_prueba", "notas"):
                self.assertIn(k, m, "%s sin %s" % (fid, k))
            self.assertTrue(m["licencia"] and m["condiciones"], fid)
            self.assertTrue(callable(f["buscar"]) and callable(f["categorias"]))

    def test_fuentes_con_clave(self):
        pedidas = {"companies_house_uk": ["COMPANIES_HOUSE_API_KEY"], "denue_mx": ["DENUE_TOKEN"],
                   "cvr_dk": ["CVR_USUARIO", "CVR_CLAVE"], "kvk_nl": ["KVK_API_KEY"]}
        for fid, req in pedidas.items():
            self.assertEqual(i.FUENTES[fid]["META"]["requiere"], req)
        for fid in ("brreg_no", "prh_fi", "sirene_fr", "krs_pl", "cnpj_br"):
            self.assertEqual(i.FUENTES[fid]["META"]["requiere"], [])

    def test_categorias(self):
        c = i.FUENTES["brreg_no"]["categorias"]("dentista")
        self.assertEqual([x["clave"] for x in c], ["86.23"])
        self.assertIn("NACE", c[0]["etiqueta"])
        self.assertEqual([x["clave"] for x in i.FUENTES["prh_fi"]["categorias"]("peluquería")], ["9621"])
        self.assertEqual(i.FUENTES["sirene_fr"]["categorias"]("restaurante")[0]["clave"], "56.10A,56.10B,56.10C")
        self.assertEqual(i.FUENTES["companies_house_uk"]["categorias"]("fontanero")[0]["clave"], "43220")
        self.assertEqual(i.FUENTES["brreg_no"]["categorias"](""), [])
        self.assertEqual(i.FUENTES["krs_pl"]["categorias"]("restaurante"), [])
        self.assertEqual(i.FUENTES["cnpj_br"]["categorias"]("restaurante"), [])
        # sin código para ese país: no se inventa
        self.assertEqual(i.FUENTES["brreg_no"]["categorias"]("taller mecanico"), [])
        self.assertTrue(i.FUENTES["sirene_fr"]["categorias"]("taller mecanico"))


# --------------------------------------------------------------------------------------------------
class TestNoruega(Base):
    def test_parseo(self):
        e = cargar("no_enheter.json")["_embedded"]["enheter"][0]
        x = i.parsear_no(e)
        self.assertEqual(x["nombre"], "EJEMPLO FRISOR AS")
        self.assertEqual(x["forma"], "AS")
        self.assertEqual(x["codigo"], "96.210")
        self.assertEqual(x["telefono"], "22 00 00 01")

    def test_buscar_params_y_registros(self):
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp(cargar("no_enheter.json"))
        regs = self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo", "desde": "2026-01-01"}, falso)
        self.assertEqual(len(llamadas), 1)
        url, kw = llamadas[0]
        self.assertEqual(url, "https://data.brreg.no/enhetsregisteret/api/enheter")
        p = kw["params"]
        self.assertEqual(p["naeringskode"], "96.21")
        self.assertEqual(p["forretningsadresse.kommune"], "OSLO")
        self.assertEqual(p["konkurs"], "false")
        self.assertEqual(p["fraRegistreringsdatoEnhetsregisteret"], "2026-01-01")
        self.assertFalse(kw["robots"])
        self.assertGreaterEqual(kw["pausa"], 1.0)
        # el empresario individual (ENK) se descarta por defecto
        self.assertEqual([r["nombre"] for r in regs], ["EJEMPLO FRISOR AS", "SEGUNDO FRISOR AS"])
        r = regs[0]
        self.assertEqual(r["fuente"], "brreg_no")
        self.assertEqual(r["id_fuente"], r["extra"]["id_nacional"]["valor"])
        self.assertNotIn("nif", r)
        self.assertEqual(r["telefono_1"], "+4722000001")
        self.assertEqual(r["telefono_2"], "+4790000001")
        self.assertEqual(comun.norm_telefono(r["telefono_1"])["e164"], "+4722000001")
        self.assertEqual(r["email"], "kontakt@example.no")
        self.assertEqual(r["web"], "www.example.no")
        self.assertEqual(r["pais"], "NO")
        self.assertIs(r["es_persona_fisica"], False)
        self.assertEqual(r["licencia"], "NLOD 2.0")
        self.assertIn("Brønnøysund", r["atribucion"])
        self.assertEqual(r["categoria_fuente"], "96.210")
        # sin contacto: no se inventa
        self.assertNotIn("telefono_1", regs[1])
        self.assertNotIn("email", regs[1])
        self.assertEqual(self.intentos()[-1]["resultado"], "hit")
        self.assertIn("1 empresarios individuales descartados", self.intentos()[-1]["motivo"])

    def test_incluir_personas_las_marca(self):
        regs = self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo", "extra": {"incluir_personas": "1"}},
                           lambda url, **kw: resp(cargar("no_enheter.json")))
        self.assertEqual(len(regs), 3)
        p = regs[2]
        self.assertIs(p["es_persona_fisica"], True)
        self.assertIn("aviso", p["extra"])

    def test_quiebra_y_liquidacion_fuera(self):
        d = cargar("no_enheter.json")
        d["_embedded"]["enheter"][0]["konkurs"] = True
        d["_embedded"]["enheter"][1]["underAvvikling"] = True
        regs = self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo"}, lambda url, **kw: resp(d))
        self.assertEqual(regs, [])

    def test_paginacion(self):
        paginas = []

        def falso(url, **kw):
            paginas.append(kw["params"]["page"])
            d = cargar("no_enheter.json")
            d["page"] = {"size": 100, "totalElements": 250, "totalPages": 3, "number": kw["params"]["page"]}
            for e in d["_embedded"]["enheter"]:
                e["organisasjonsnummer"] = "9%d%07d" % (kw["params"]["page"], int(e["organisasjonsnummer"]) % 10 ** 7)
            return resp(d)
        regs = self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo"}, falso)
        self.assertEqual(paginas, [0, 1, 2])
        self.assertEqual(len(regs), 6)

    def test_limite(self):
        regs = self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo", "limite": 1},
                           lambda url, **kw: resp(cargar("no_enheter.json")))
        self.assertEqual(len(regs), 1)

    def test_texto_se_traduce_a_codigo(self):
        vistos = []

        def falso(url, **kw):
            vistos.append(kw["params"])
            return resp(cargar("no_enheter.json"))
        self.buscar("brreg_no", {"texto": "dentista", "cp": "0254"}, falso)
        self.assertEqual(vistos[0]["naeringskode"], "86.23")
        self.assertEqual(vistos[0]["forretningsadresse.postnummer"], "0254")

    def test_sin_actividad_o_sin_sitio_no_pide(self):
        no = mock.Mock(side_effect=AssertionError("no debe pedir"))
        self.assertEqual(self.buscar("brreg_no", {"municipio": "Oslo"}, no), [])
        self.assertEqual(self.buscar("brreg_no", {"categorias": ["96.21"]}, no), [])
        self.assertEqual([x["resultado"] for x in self.intentos()], ["no_aplica", "no_aplica"])

    def test_otro_pais_no_aplica(self):
        no = mock.Mock(side_effect=AssertionError("no debe pedir"))
        self.assertEqual(self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Madrid", "pais": "es"}, no), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "no_aplica")

    def test_429_es_muro_y_se_para(self):
        n = []

        def falso(url, **kw):
            n.append(1)
            return resp("Too Many Requests", 429)
        regs = self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo"}, falso)
        self.assertEqual(regs, [])
        self.assertEqual(len(n), 1)
        self.assertEqual(self.intentos()[-1]["resultado"], "muro")

    def test_error_de_red_no_lanza(self):
        def falso(url, **kw):
            return comun.Respuesta(ok=False, status=0, error="sin red")
        self.assertEqual(self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo"}, falso), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")

    def test_excepcion_interna_no_sale(self):
        def falso(url, **kw):
            raise RuntimeError("boom")
        self.assertEqual(self.buscar("brreg_no", {"categorias": ["96.21"], "municipio": "Oslo"}, falso), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")


# --------------------------------------------------------------------------------------------------
class TestFinlandia(Base):
    def test_parseo(self):
        cs = cargar("fi_companies.json")["companies"]
        x = i.parsear_fi(cs[1])
        self.assertEqual(x["nombre"], "Estudio Muestra Oy")
        self.assertEqual(x["web"], "www.example.fi")
        self.assertEqual(x["codigo"], "96210")
        self.assertEqual(x["ciudad"], "Helsinki")
        self.assertFalse(x["persona"])
        self.assertEqual(x["estado"], "1")
        self.assertTrue(i.parsear_fi(cs[2])["fin"] or i.parsear_fi(cs[2])["estado"] != "1")

    def test_buscar(self):
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp(cargar("fi_companies.json"))
        regs = self.buscar("prh_fi", {"categorias": ["9621"], "municipio": "Helsinki"}, falso)
        self.assertEqual(len(llamadas), 1)   # 3 resultados < 100: no se pide otra página
        p = llamadas[0][1]["params"]
        self.assertEqual(p["mainBusinessLine"], "9621")
        self.assertEqual(p["location"], "Helsinki")
        self.assertEqual(p["page"], 1)
        self.assertEqual([r["nombre"] for r in regs], ["Ejemplo Kampaamo Oy", "Estudio Muestra Oy"])   # la cerrada no
        r = regs[1]
        self.assertEqual(r["id_fuente"], r["extra"]["id_nacional"]["valor"])
        self.assertNotIn("nif", r)
        self.assertEqual(r["web"], "www.example.fi")
        self.assertNotIn("web", regs[0])
        self.assertEqual(r["pais"], "FI")
        self.assertEqual(r["licencia"], "CC BY 4.0")
        self.assertIn("cerradas", self.intentos()[-1]["motivo"])

    def test_filtra_por_prefijo(self):
        d = cargar("fi_companies.json")
        d["companies"][0]["mainBusinessLine"]["type"] = "85510"   # la API busca «contiene»: 5510 está dentro de 85510
        d["companies"][1]["mainBusinessLine"]["type"] = "55100"
        regs = self.buscar("prh_fi", {"categorias": ["5510"], "municipio": "Helsinki"}, lambda url, **kw: resp(d))
        self.assertEqual([r["nombre"] for r in regs], ["Estudio Muestra Oy"])

    def test_persona_fisica(self):
        d = cargar("fi_companies.json")
        for f in d["companies"][0]["companyForms"]:
            f["descriptions"] = [{"languageCode": "3", "description": "Private trader"}]
        regs = self.buscar("prh_fi", {"categorias": ["9621"], "municipio": "Helsinki"}, lambda url, **kw: resp(copy.deepcopy(d)))
        self.assertEqual([r["nombre"] for r in regs], ["Estudio Muestra Oy"])
        regs = self.buscar("prh_fi", {"categorias": ["9621"], "municipio": "Helsinki", "extra": {"incluir_personas": True}},
                           lambda url, **kw: resp(copy.deepcopy(d)))
        self.assertIs(regs[0]["es_persona_fisica"], True)

    def test_paginas_no_se_pasa(self):
        paginas = []

        def falso(url, **kw):
            paginas.append(kw["params"]["page"])
            d = cargar("fi_companies.json")
            d["totalResults"] = 150
            for k, c in enumerate(d["companies"]):
                c["businessId"]["value"] = "%d%d-0" % (kw["params"]["page"], k)
            return resp(d)
        self.buscar("prh_fi", {"categorias": ["9621"], "municipio": "Helsinki"}, falso)
        self.assertEqual(paginas, [1, 2])   # 150 resultados = 2 páginas de 100

    def test_fechas_y_cp(self):
        vistos = []

        def falso(url, **kw):
            vistos.append(kw["params"])
            return resp({"totalResults": 0, "companies": []})
        self.buscar("prh_fi", {"texto": "zzzz", "cp": "00100", "desde": "2026-06-01", "hasta": "2026-11-01"}, falso)
        p = vistos[0]
        self.assertEqual(p["mainBusinessLine"], "zzzz")   # texto sin código: búsqueda por texto de la API
        self.assertEqual(p["postCode"], "00100")
        self.assertEqual(p["registrationDateStart"], "2026-06-01")
        self.assertEqual(p["registrationDateEnd"], "2026-11-01")

    def test_sin_actividad(self):
        self.assertEqual(self.buscar("prh_fi", {"municipio": "Helsinki"}, mock.Mock(side_effect=AssertionError)), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "no_aplica")


# --------------------------------------------------------------------------------------------------
class TestFrancia(Base):
    def resultado(self):
        return cargar("fr_search.json")["results"][0]

    def test_parseo_solo_abiertos(self):
        ests, motivo = i.parsear_fr(self.resultado())
        self.assertEqual(motivo, "")
        self.assertEqual(len(ests), 1)   # el segundo matching está cerrado (F)
        e = ests[0]
        self.assertEqual(e["siret"], "31890644300001")
        self.assertEqual(e["nombre"], "EJEMPLO GRILL")
        self.assertEqual(e["direccion"], "1 RUE EJEMPLO")   # sin «33000 BORDEAUX» al final
        self.assertEqual((e["lat"], e["lon"]), (44.84, -0.58))
        self.assertEqual(e["naf"], "56.10A")

    def test_parseo_descartes(self):
        r = self.resultado()
        r["statut_diffusion"] = "P"
        self.assertEqual(i.parsear_fr(r), ([], "no_diffusible"))
        r = self.resultado()
        r["opposition_diffusion_commerciale"] = True
        self.assertEqual(i.parsear_fr(r), ([], "oposicion"))
        r = self.resultado()
        r["complements"]["est_entrepreneur_individuel"] = True
        self.assertTrue(i.parsear_fr(r)[0][0]["persona"])

    def test_buscar_por_cp(self):
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp(cargar("fr_search.json"))
        regs = self.buscar("sirene_fr", {"categorias": ["56.10A,56.10C"], "cp": "33000"}, falso)
        url, kw = llamadas[0]
        self.assertEqual(url, "https://recherche-entreprises.api.gouv.fr/search")
        p = kw["params"]
        self.assertEqual(p["activite_principale"], "56.10A,56.10C")
        self.assertEqual(p["code_postal"], "33000")
        self.assertEqual(p["etat_administratif"], "A")
        self.assertFalse(kw["robots"])
        self.assertEqual(len(regs), 1)
        r = regs[0]
        self.assertEqual(r["id_fuente"], "31890644300001")
        self.assertEqual(r["extra"]["siren"], "318906443")
        self.assertEqual(r["extra"]["id_nacional"], {"tipo": "SIRET", "valor": "31890644300001"})
        self.assertNotIn("nif", r)
        self.assertEqual(r["lat"], 44.84)
        self.assertEqual(r["categoria"], "Restaurantes")
        self.assertEqual(r["licencia"], "Licence Ouverte Etalab 2.0")
        self.assertNotIn("dirigeants", json.dumps(r))
        self.assertNotIn("telefono_1", r)

    def test_buscar_cerca_de_un_punto(self):
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp(cargar("fr_search.json"))
        zona = {"nombre": "Bordeaux, Gironde, France", "lat": 44.84, "lon": -0.58, "pais": "fr"}
        self.buscar("sirene_fr", {"categorias": ["56.10A"], "zona": zona, "lat": 44.84, "lon": -0.58, "radio_km": 2}, falso)
        url, kw = llamadas[0]
        self.assertTrue(url.endswith("/near_point"))
        self.assertEqual((kw["params"]["lat"], kw["params"]["long"], kw["params"]["radius"]), (44.84, -0.58, 2.0))

    def test_persona_y_fechas(self):
        d = cargar("fr_search.json")
        d["results"][0]["complements"]["est_entrepreneur_individuel"] = True
        regs = self.buscar("sirene_fr", {"categorias": ["56.10A"], "cp": "33000"}, lambda url, **kw: resp(copy.deepcopy(d)))
        self.assertEqual(regs, [])
        regs = self.buscar("sirene_fr", {"categorias": ["56.10A"], "cp": "33000", "extra": {"incluir_personas": "1"}},
                           lambda url, **kw: resp(copy.deepcopy(d)))
        self.assertIs(regs[0]["es_persona_fisica"], True)
        d = cargar("fr_search.json")
        regs = self.buscar("sirene_fr", {"categorias": ["56.10A"], "cp": "33000", "desde": "2020-01-01"}, lambda url, **kw: resp(d))
        self.assertEqual(regs, [])   # el filtro del servidor no funciona: se filtra aquí

    def test_codigo_invalido_o_sin_sitio(self):
        no = mock.Mock(side_effect=AssertionError("no debe pedir"))
        self.assertEqual(self.buscar("sirene_fr", {"categorias": ["5610"], "cp": "33000"}, no), [])
        self.assertEqual(self.buscar("sirene_fr", {"categorias": ["56.10A"]}, no), [])
        self.assertEqual([x["resultado"] for x in self.intentos()], ["no_aplica", "no_aplica"])

    def test_400_es_error(self):
        regs = self.buscar("sirene_fr", {"categorias": ["56.10A"], "cp": "33000"},
                           lambda url, **kw: resp({"erreur": "x"}, 400))
        self.assertEqual(regs, [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")


# --------------------------------------------------------------------------------------------------
class TestPolonia(Base):
    def test_parseo_sin_personas(self):
        x = i.parsear_krs(cargar("krs_empresa.json"))
        self.assertEqual(x["nombre"], "POLSKIE KOLEJE PAŃSTWOWE SPÓŁKA AKCYJNA")
        self.assertEqual(x["nip"], "5250000251")
        self.assertEqual(x["cp"], "02-305")
        self.assertEqual(x["calle"], "ALEJE JEROZOLIMSKIE 142A")
        self.assertEqual(x["web"], "WWW.PKP.PL")
        self.assertEqual(x["pkd"], "70.10.Z")
        self.assertEqual(x["fecha"], "2026-10-08")
        self.assertIn("PREZES ZARZĄDU", x["cargos"])
        self.assertNotIn("APELLIDO", json.dumps(x))

    def test_buscar(self):
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp(cargar("krs_empresa.json"))
        regs = self.buscar("krs_pl", {"extra": {"krs": "19193"}}, falso)
        self.assertEqual(llamadas[0][0], "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/0000019193")
        self.assertEqual(llamadas[0][1]["params"], {"rejestr": "P", "format": "json"})
        r = regs[0]
        self.assertEqual(r["id_fuente"], "0000019193")
        self.assertEqual(r["extra"]["nip"], "5250000251")
        self.assertNotIn("nif", r)
        self.assertEqual(r["pais"], "PL")
        self.assertIs(r["es_persona_fisica"], False)
        self.assertEqual(r["web"], "WWW.PKP.PL")
        self.assertNotIn("APELLIDO", json.dumps(r))
        self.assertNotIn("NOMBRE", json.dumps(r))

    def test_404_y_numero_invalido(self):
        regs = self.buscar("krs_pl", {"extra": {"krs": "0000000001,abc"}}, lambda url, **kw: resp("", 404))
        self.assertEqual(regs, [])
        res = [x["resultado"] for x in self.intentos()]
        self.assertIn("miss", res)
        self.assertIn("no_aplica", res)

    def test_sin_numeros_explica(self):
        self.assertEqual(self.buscar("krs_pl", {"texto": "bakery", "municipio": "Warszawa"}, mock.Mock(side_effect=AssertionError)), [])
        self.assertIn("no tiene búsqueda", self.intentos()[-1]["motivo"])


# --------------------------------------------------------------------------------------------------
class TestBrasil(Base):
    def test_cnpj_valido(self):
        self.assertEqual(i.cnpj_valido("00.000.000/0001-91"), "00000000000191")
        self.assertEqual(i.cnpj_valido("11222333000181"), "11222333000181")
        self.assertIsNone(i.cnpj_valido("11222333000182"))
        self.assertIsNone(i.cnpj_valido("123"))
        self.assertIsNone(i.cnpj_valido("11111111111111"))

    def test_parseo(self):
        x = i.parsear_cnpj(cargar("cnpj_brasilapi.json"))
        self.assertEqual(x["razon"], "BANCO DO BRASIL SA")
        self.assertEqual(x["cp"], "70040-912")
        self.assertEqual(x["tel1"], "1100000000")
        self.assertEqual(x["cnae"], "6422100")
        self.assertFalse(x["persona"])
        self.assertEqual(x["email"], "")

    def test_buscar(self):
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp(cargar("cnpj_brasilapi.json"))
        regs = self.buscar("cnpj_br", {"extra": {"cnpj": "00.000.000/0001-91"}}, falso)
        self.assertEqual(llamadas[0][0], "https://brasilapi.com.br/api/cnpj/v1/00000000000191")
        self.assertGreaterEqual(llamadas[0][1]["pausa"], 1.5)
        r = regs[0]
        self.assertEqual(r["nombre"], "DIRECAO GERAL")
        self.assertEqual(r["razon_social"], "BANCO DO BRASIL SA")
        self.assertEqual(r["id_fuente"], "00000000000191")
        self.assertEqual(r["extra"]["id_nacional"]["tipo"], "CNPJ")
        self.assertNotIn("nif", r)
        self.assertEqual(r["telefono_1"], "+551100000000")
        self.assertNotIn("telefono_2", r)
        self.assertNotIn("email", r)
        self.assertEqual(r["provincia"], "DF")
        self.assertEqual(r["pais"], "BR")
        self.assertNotIn("qsa", json.dumps(r))
        self.assertEqual(self.intentos()[-1]["resultado"], "hit")

    def test_espejo_si_cae_la_principal(self):
        urls = []

        def falso(url, **kw):
            urls.append(url)
            if "brasilapi" in url:
                return resp("boom", 500)
            return resp(cargar("cnpj_brasilapi.json"))
        regs = self.buscar("cnpj_br", {"extra": {"cnpj": "00000000000191"}}, falso)
        self.assertEqual(urls, ["https://brasilapi.com.br/api/cnpj/v1/00000000000191", "https://minhareceita.org/00000000000191"])
        self.assertEqual(len(regs), 1)

    def test_muro_no_va_al_espejo(self):
        urls = []

        def falso(url, **kw):
            urls.append(url)
            return resp("slow down", 429)
        self.assertEqual(self.buscar("cnpj_br", {"extra": {"cnpj": "00000000000191"}}, falso), [])
        self.assertEqual(len(urls), 1)
        self.assertEqual(self.intentos()[-1]["resultado"], "muro")

    def test_mei_es_persona(self):
        d = cargar("cnpj_brasilapi.json")
        d["codigo_natureza_juridica"] = 2135
        regs = self.buscar("cnpj_br", {"extra": {"cnpj": "00000000000191"}}, lambda url, **kw: resp(d))
        self.assertIs(regs[0]["es_persona_fisica"], True)
        self.assertIn("aviso", regs[0]["extra"])

    def test_cnpj_invalido_y_sin_cnpj(self):
        no = mock.Mock(side_effect=AssertionError("no debe pedir"))
        self.assertEqual(self.buscar("cnpj_br", {"extra": {"cnpj": "123"}}, no), [])
        self.assertEqual(self.intentos()[0]["resultado"], "no_aplica")
        self.assertIn("no válido", self.intentos()[0]["motivo"])
        n = len(self.intentos())
        self.assertEqual(self.buscar("cnpj_br", {"texto": "padaria", "municipio": "Sao Paulo"}, no), [])
        self.assertEqual(self.intentos()[n]["resultado"], "no_aplica")
        self.assertIn("no tiene búsqueda", self.intentos()[n]["motivo"])

    def test_inactiva_avisa(self):
        d = cargar("cnpj_brasilapi.json")
        d["descricao_situacao_cadastral"] = "BAIXADA"
        regs = self.buscar("cnpj_br", {"extra": {"cnpj": "00000000000191"}}, lambda url, **kw: resp(d))
        self.assertIn("aviso_situacion", regs[0]["extra"])


# --------------------------------------------------------------------------------------------------
class TestConClave(Base):
    def test_sin_clave_no_pide_y_lo_dice(self):
        no = mock.Mock(side_effect=AssertionError("no debe pedir"))
        pruebas = {"companies_house_uk": {"categorias": ["56101"], "municipio": "Bristol"},
                   "denue_mx": {"texto": "dentista", "lat": 19.4, "lon": -99.1},
                   "cvr_dk": {"texto": "frisor"}, "kvk_nl": {"texto": "kapper"}}
        for fid, cons in pruebas.items():
            self.assertEqual(self.buscar(fid, cons, no), [])
            ult = self.intentos()[-1]
            self.assertEqual((ult["fuente"], ult["resultado"]), (fid, "sin_clave"), fid)
            self.assertIn(i.FUENTES[fid]["META"]["requiere"][0], ult["motivo"])

    def test_companies_house_con_clave(self):
        os.environ["COMPANIES_HOUSE_API_KEY"] = "clave-de-prueba"
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp({"items": [{"company_name": "EJEMPLO BAR LTD", "company_number": "01234567", "sic_codes": ["56302"],
                                    "date_of_creation": "2020-05-01",
                                    "registered_office_address": {"address_line_1": "1 Calle Falsa", "postal_code": "BS1 1AA", "locality": "Bristol"}}]})
        regs = self.buscar("companies_house_uk", {"categorias": ["56302"], "municipio": "Bristol"}, falso)
        url, kw = llamadas[0]
        self.assertTrue(kw["cabeceras"]["Authorization"].startswith("Basic "))
        self.assertEqual(kw["params"]["sic_codes"], "56302")
        self.assertEqual(kw["params"]["location"], "Bristol")
        self.assertEqual(kw["cache_dias"], 0)
        self.assertEqual(regs[0]["nombre"], "EJEMPLO BAR LTD")
        self.assertEqual(regs[0]["pais"], "GB")
        self.assertNotIn("nif", regs[0])
        self.assertNotIn("clave-de-prueba", json.dumps(self.intentos()))

    def test_denue_no_deja_el_token_en_el_libro(self):
        os.environ["DENUE_TOKEN"] = "token-secreto-123"
        urls = []

        def falso(url, **kw):
            urls.append((url, kw))
            return resp("Acceso denegado", 500)
        self.buscar("denue_mx", {"texto": "dentista", "lat": 19.4, "lon": -99.1}, falso)
        self.assertIn("token-secreto-123", urls[0][0])
        self.assertEqual(urls[0][1]["cache_dias"], 0)
        self.assertNotIn("token-secreto-123", json.dumps(self.intentos()))

    def test_denue_registros(self):
        os.environ["DENUE_TOKEN"] = "tk"
        d = [{"CLEE": "09001", "Nombre": "CLINICA EJEMPLO", "Razon_social": "", "Calle": "REFORMA", "Num_Exterior": "10",
              "CP": "06600", "Ubicacion": "CUAUHTEMOC, CDMX", "Telefono": "5500000000", "Correo_e": "INFO@EJEMPLO.MX",
              "Sitio_internet": "0", "Latitud": "19.43", "Longitud": "-99.14", "Clase_actividad": "Consultorios dentales"}]
        regs = self.buscar("denue_mx", {"texto": "dentista", "lat": 19.4, "lon": -99.1}, lambda url, **kw: resp(d))
        r = regs[0]
        self.assertEqual(r["telefono_1"], "+525500000000")
        self.assertEqual(r["email"], "info@ejemplo.mx")
        self.assertNotIn("web", r)
        self.assertEqual(r["lat"], 19.43)

    def test_cvr_y_kvk_con_clave_dicen_que_no_hay_conector(self):
        os.environ["KVK_API_KEY"] = "x"
        self.assertEqual(self.buscar("kvk_nl", {"texto": "kapper"}, mock.Mock(side_effect=AssertionError)), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "no_aplica")


class TestCosteYFuentesSinConector(unittest.TestCase):
    def test_kvk_es_de_pago_y_cz_fuentes_distingue_las_sin_conector(self):
        import contextlib, io
        import cz
        self.assertEqual(i.FUENTES["kvk_nl"]["META"]["coste"], "de pago")
        self.assertEqual(i.FUENTES["cvr_dk"]["META"]["coste"], "gratis con clave")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cz.main(["fuentes", "--pais", "NL"])
        lin = [x for x in out.getvalue().splitlines() if "kvk_nl" in x]
        self.assertTrue(lin and "SIN CONECTOR" in lin[0] and "de pago" in lin[0])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cz.main(["fuentes", "--pais", "NO"])
        self.assertNotIn("SIN CONECTOR", [x for x in out.getvalue().splitlines() if "brreg_no" in x][0])


if __name__ == "__main__":
    unittest.main()
