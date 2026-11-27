"""Fuente de mentira para probar cz.py sin red. Genera negocios inventados y deterministas."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import comun

META = {
    "id": "falsa", "nombre": "Fuente de mentira", "familia": "pruebas", "paises": ["ES"],
    "da": ["nombre", "direccion", "telefono", "web", "email"], "coste": "gratis", "requiere": [],
    "por_defecto": False, "licencia": "CC0", "atribucion": "datos inventados para tests",
    "condiciones": "ninguna", "estado_prueba": "solo tests", "notas": "",
}
ULTIMA_CONSULTA = {}


def categorias(texto):
    cats = [{"clave": "dentist", "etiqueta": "Dentistas", "n": 3}, {"clave": "bakery", "etiqueta": "Panaderías", "n": None}]
    t = (texto or "").lower()
    return [c for c in cats if t in c["clave"] or t in c["etiqueta"].lower() or t == "dentista" and c["clave"] == "dentist"]


def registrar(sub):
    sub.add_argument("--sabor", help="opción propia de la fuente falsa")


def buscar(consulta):
    ULTIMA_CONSULTA.clear()
    ULTIMA_CONSULTA.update(consulta)
    if (consulta.get("extra") or {}).get("explota") == "antes":
        raise RuntimeError("fallo de la fuente de mentira")
    anota = (consulta.get("extra") or {}).get("anota")
    if anota == "error":                  # como Overpass caído: anota el fallo y no devuelve nada
        comun.anotar_intento("buscar", "falsa", "error", "ningún servidor respondió (de mentira)")
        return
    if anota == "parcial":                # devuelve algo y anota una página caída
        comun.anotar_intento("buscar", "falsa", "error", "la página 2 no respondió (de mentira)")
    n = int(consulta.get("limite") or 500)
    for i in range(1, min(n, 6) + 1):
        campos = dict(nombre="Clínica Falsa %d" % i, fuente="falsa", id_fuente="F%d" % i,
                      direccion="Calle Inventada %d" % i, categoria="dentist")
        if i % 2:
            campos["telefono_1"] = "976 55 50 %02d" % i
        if i % 3 == 0:
            campos["web"] = "https://www.clinicafalsa%d.example" % i
        if i == 1:
            campos["email"] = "info@clinicafalsa1.example"
        if i <= 4:
            campos["lat"], campos["lon"] = 41.65 + i / 1000.0, -0.88
        yield comun.registro_crudo(**campos)
    yield {"nombre": "", "id_fuente": "MAL"}          # registro roto: cz lo descarta
    if (consulta.get("extra") or {}).get("explota") == "despues":
        raise RuntimeError("se cae a mitad")
