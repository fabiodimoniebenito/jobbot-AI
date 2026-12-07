"""Ubicación normalizada de las ofertas (D54)."""
import pytest

from jobbot.domain.lugares import ciudad_de_areas, clave, modalidad, normalizar_ciudad, pais_de, ubicar


@pytest.mark.parametrize("texto, ciudad", [
    ("Madrid, Comunidad de Madrid", "Madrid"),
    ("madrid", "Madrid"),
    ("MADRID (Híbrido)", "Madrid"),
    ("Pozuelo de Alarcón, Madrid", "Pozuelo"),
    ("Zurich, Switzerland", "Zürich"),
    ("28001 Madrid", "Madrid"),
    ("Remoto · Madrid", "Madrid"),
    ("100% remoto", None),
    ("Remote", None),
    ("España", None),
    ("Comunidad de Madrid, España", None),
    ("", None),
    (None, None),
])
def test_normalizar_ciudad(texto, ciudad):
    assert normalizar_ciudad(texto) == ciudad


def test_acentos_y_mayusculas_dan_la_misma_clave():
    assert clave("Málaga") == clave("MALAGA") == "malaga"
    assert normalizar_ciudad("Málaga") == "Málaga"


def test_distritos_solo_si_la_fuente_dice_la_ciudad():
    assert ciudad_de_areas(["España", "Madrid", "Chamartín"]) == "Madrid"
    assert ciudad_de_areas(["UK", "London", "Central London", "Holborn"]) == "London"
    assert ciudad_de_areas(["España", "Madrid", "Getafe"]) == "Getafe"  # municipio del área: aparte
    assert ciudad_de_areas(["España", "Castilla y León", "Salamanca"]) == "Salamanca"  # la ciudad, no el distrito
    assert ciudad_de_areas(["España"]) is None


@pytest.mark.parametrize("textos, descripcion, esperado", [
    (("Madrid (híbrido)",), None, "hibrido"),
    (("Remote", "Java Developer"), None, "remoto"),
    (("Madrid", "Backend 100% remoto"), None, "remoto"),
    (("Madrid", "Backend"), "Trabajo presencial en Madrid", None),  # "presencial" solo cuenta en ubicación/título
    (("Madrid", "Backend"), "Modelo híbrido: 3 días en oficina", "hibrido"),
    (("Madrid", "Backend"), "You will join our remote team", None),  # en la descripción, "remote" es ambiguo
    (("Madrid", "Backend"), "Posibilidad de teletrabajo", "remoto"),
    (("Madrid", "Backend"), "Teletrabajo parcial.", "hibrido"),
    (("Madrid", "Backend"), "2 días de teletrabajo a la semana", "hibrido"),
    (("On-site", "Backend"), None, "presencial"),
])
def test_modalidad(textos, descripcion, esperado):
    assert modalidad(*textos, descripcion=descripcion) == esperado


def test_pais():
    assert pais_de("Madrid, España") == "es"
    assert pais_de("Madrid") == "es"  # ciudad frecuente
    assert pais_de("Dublin, Ireland") == "ie"
    assert pais_de("Villanueva de Algo") is None


def test_ubicar_respeta_la_fuente_y_rellena_lo_que_falta():
    assert ubicar({"ubicacion": "Madrid (Híbrido)", "puesto": "Backend"}) == {
        "ciudad": "Madrid", "pais": "es", "modalidad": "hibrido", "remoto": 0}
    adzuna = ubicar({"ciudad": "Chamartín", "pais": "es", "ubicacion": "Chamartín, Madrid", "remoto": 1})
    assert adzuna["pais"] == "es" and adzuna["modalidad"] == "remoto" and adzuna["remoto"] == 1
    assert ubicar({"ubicacion": "Remoto", "puesto": "Java"}) == {
        "ciudad": None, "pais": None, "modalidad": "remoto", "remoto": 1}
    # sin datos no se inventa nada (y al guardar no pisa lo que hubiera)
    assert ubicar({"empresa": "Acme"}) == {"ciudad": None, "pais": None, "modalidad": None, "remoto": None}
