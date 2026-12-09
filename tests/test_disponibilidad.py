"""¿Sigue abierta la oferta? (D71): el veredicto, sin red."""
import pytest

from jobbot.domain.disponibilidad import ABIERTA, CERRADA, DESCONOCIDO, veredicto


@pytest.mark.parametrize("codigo, texto, esperado", [
    (410, "", CERRADA),
    (404, "", CERRADA),
    (200, "Búsqueda avanzada  Lo sentimos, este empleo ya no está disponible  Junior Analyst", CERRADA),  # Adzuna
    (200, "Backend Developer · Acme · Madrid  No longer accepting applications", CERRADA),  # LinkedIn
    (200, "Diese Stelle ist leider nicht mehr verfügbar.", CERRADA),
    (200, "Cette offre n'est plus disponible.", CERRADA),
    (200, "This position has been filled.", CERRADA),
    (200, "Backend Developer. Requisitos: Java, Spring. Inscríbete ya.", ABIERTA),
    # palabras sueltas que salen en páginas abiertas no la cierran
    (200, "Closed-loop systems. Your visa may have expired? We help. Store closed on Sundays.", ABIERTA),
    (403, "", DESCONOCIDO),  # Jooble
    (429, "", DESCONOCIDO),  # LinkedIn, a ratos
    (500, "", DESCONOCIDO),
    (None, "", DESCONOCIDO),  # sin red
])
def test_veredicto(codigo, texto, esperado):
    estado, motivo = veredicto(codigo, texto, "www.x.test")
    assert estado == esperado and motivo


def test_frase_partida_en_varias_lineas():
    assert veredicto(200, "Backend Developer\nNo longer\n  accepting applications", "x")[0] == CERRADA


def test_enlace_mal_formado_no_rompe_la_comprobacion():
    import importlib

    from jobbot.infra import disponibilidad

    real = importlib.reload(disponibilidad)  # conftest la simula; esta falla antes de salir a la red
    assert real.comprobar("https://[empleo")[0] == DESCONOCIDO
    assert real.comprobar("")[0] == DESCONOCIDO
