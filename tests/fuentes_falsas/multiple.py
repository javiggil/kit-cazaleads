"""Fichero con varias fuentes de mentira (formato FUENTES = {...})."""
def _buscar_a(consulta):
    yield {"nombre": "Alfa", "fuente": "multi_a", "id_fuente": "1", "web": "https://alfa.example"}

def _buscar_b(consulta):
    yield {"nombre": "Beta", "fuente": "multi_b", "id_fuente": "1"}

FUENTES = {
    "multi_a": {"META": {"id": "multi_a", "nombre": "Multi A", "familia": "pruebas", "paises": ["*"], "coste": "gratis",
                         "requiere": [], "por_defecto": True}, "buscar": _buscar_a, "categorias": None},
    "multi_b": {"META": {"id": "multi_b", "nombre": "Multi B", "familia": "pruebas", "paises": ["PT"], "coste": "clave",
                         "requiere": ["CZ_CLAVE_INEXISTENTE_XYZ"], "por_defecto": False}, "buscar": _buscar_b},
}
