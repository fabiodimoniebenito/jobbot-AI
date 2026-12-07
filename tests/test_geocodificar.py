"""M3: geocodificación por (ciudad, país) con caché y al ritmo de Nominatim (sin red: sesión y reloj simulados)."""
import pytest

from jobbot.infra import busquedas, db, geo, storage
from jobbot.services import radar


class Resp:
    def __init__(self, datos):
        self.status_code, self._datos = 200, datos

    def json(self):
        return self._datos


class Sesion:
    """Responde según la ciudad pedida; apunta cada petición."""

    def __init__(self, **coords):
        self.coords, self.pedidas = coords, []

    def get(self, url, params, headers, timeout):
        self.pedidas.append((params["q"], params.get("countrycodes")))
        c = self.coords.get(params["q"])
        return Resp([{"lat": str(c[0]), "lon": str(c[1])}] if c else [])


class Reloj:
    """time.monotonic y time.sleep falsos: dormir solo adelanta el reloj."""

    def __init__(self):
        self.ahora, self.dormido = 100.0, []

    def monotonic(self):
        return self.ahora

    def sleep(self, s):
        self.dormido.append(round(s, 3))
        self.ahora += s


@pytest.fixture
def base(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "jobbot.db")
    monkeypatch.setattr(storage, "OFFERS_HTML", tmp_path / "ofertas.html")
    monkeypatch.setattr(storage, "LOG_FILE", tmp_path / "registro.csv")


def _oferta(n, ubicacion, **extra):
    storage.record_offer("apta", {"empresa": f"E{n}", "puesto": "Dev", "url": f"https://x.test/{n}",
                                  "ubicacion": ubicacion, **extra})


def _coords(empresa):
    filas, _ = storage.consultar(q=empresa)
    return filas[0]["lat"], filas[0]["lon"]


def test_una_peticion_por_ciudad_y_pais(base):
    _oferta(1, "Madrid, España")
    _oferta(2, "Madrid (Híbrido)", pais="es")
    _oferta(3, "Getafe", pais="es")
    _oferta(4, "Remoto", remoto=1)
    s = Sesion(madrid=(40.4, -3.7), getafe=(40.3, -3.73))
    assert radar.ubicar(sesion=s) == {"revisadas": 3, "ubicadas": 3}
    assert sorted(s.pedidas) == [("getafe", "es"), ("madrid", "es")]
    assert _coords("E1") == _coords("E2") == (40.4, -3.7)
    assert _coords("E4") == (None, None)  # las remotas no van al mapa


def test_usa_la_cache_y_no_repite_las_no_encontradas(base):
    _oferta(1, "Ningunsitio")
    s = Sesion()
    assert radar.ubicar(sesion=s) == {"revisadas": 1, "ubicadas": 0}
    assert radar.ubicar(sesion=s) == {"revisadas": 1, "ubicadas": 0}
    assert len(s.pedidas) == 1  # la segunda vez sale de la caché ("no encontrado" también se guarda)
    _oferta(2, "Zúrich, Suiza")
    with db.transaccion() as con:  # ya buscada otro día
        con.execute("INSERT INTO geocache (lugar, lat, lon, fuente) VALUES ('zurich, ch', 47.37, 8.54, 'nominatim')")
    assert radar.ubicar(sesion=s)["ubicadas"] == 1 and len(s.pedidas) == 1
    assert _coords("E2") == (47.37, 8.54)


def test_sin_pais_usa_el_de_la_busqueda(base):
    b = busquedas.crear({"nombre": "Java", "palabras": "java", "pais": "fr", "fuentes": ["adzuna"]})
    _oferta(1, "Lyon", busqueda_id=b)
    s = Sesion(lyon=(45.76, 4.84))
    assert radar.ubicar(sesion=s)["ubicadas"] == 1
    assert s.pedidas == [("lyon", "fr")]


def test_respeta_el_ritmo_de_nominatim(base, monkeypatch):
    reloj = Reloj()
    monkeypatch.setattr(geo, "time", reloj)
    monkeypatch.setattr(geo, "_INTERVALO", 1.1)
    monkeypatch.setattr(geo, "_ultima", 0.0)
    for n, ciudad in enumerate(["Madrid", "Getafe", "Toledo"]):
        _oferta(n, ciudad, pais="es")
    radar.ubicar(sesion=Sesion())
    # la primera sale enseguida (la última petición fue hace mucho); las otras esperan 1,1 s cada una
    assert reloj.dormido == [1.1, 1.1]


def test_otra_peticion_mientras_ubica_no_repite_trabajo(base, monkeypatch):
    _oferta(1, "Madrid", pais="es")
    llamadas = []

    def geocodificar(lugar, pais, **kw):
        llamadas.append(lugar)
        if len(llamadas) == 1:  # mientras corre, llega otra oferta y otra petición de ubicar
            _oferta(2, "Getafe", pais="es")
            assert radar.ubicar() == {"revisadas": 0, "ubicadas": 0, "en_curso": True}
        return (40.0, -3.0)

    monkeypatch.setattr(geo, "geocodificar", geocodificar)
    assert radar.ubicar() == {"revisadas": 2, "ubicadas": 2}  # la que corría da otra vuelta y sitúa Getafe
    assert llamadas == ["Madrid", "Getafe"]
