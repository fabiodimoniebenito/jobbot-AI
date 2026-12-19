"""Turno de Ollama (D66): una llamada al modelo local a la vez, entre hilos y entre procesos."""
import subprocess
import sys
import threading
import time

import pytest

from jobbot.infra import db
from jobbot.infra import tareas as infra_tareas
from jobbot.infra.cerrojo import bloquear, soltar
from jobbot.llm import client, cola
from jobbot.services import tareas


@pytest.fixture(autouse=True)
def _rapido(monkeypatch):
    monkeypatch.setattr(cola, "ESPERA", 0.01)
    monkeypatch.setattr(cola, "AVISO_CADA", 0.05)


class _Resp:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"message": {"content": '{"ok": true}'}, "done_reason": "stop"}


def test_las_llamadas_a_ollama_van_de_una_en_una(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    dentro, maximo, cerrojo = 0, 0, threading.Lock()

    def post(*a, **k):
        nonlocal dentro, maximo
        with cerrojo:
            dentro += 1
            maximo = max(maximo, dentro)
        time.sleep(0.05)
        with cerrojo:
            dentro -= 1
        return _Resp()

    monkeypatch.setattr(client.requests, "post", post)
    with db.lectura():  # la base ya existe, como en la real (crearla desde cuatro hilos a la vez no es el caso)
        pass
    respuestas = []
    hilos = [threading.Thread(target=lambda: respuestas.append(client.claude_json("s", "u"))) for _ in range(4)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(10)
    assert respuestas == [{"ok": True}] * 4 and maximo == 1


def test_el_cerrojo_es_por_archivo_abierto(tmp_path):
    """Lo que ve otro proceso: una segunda apertura no lo consigue hasta que se suelta."""
    ruta = tmp_path / "x.lock"
    with open(ruta, "a+b") as a, open(ruta, "a+b") as b:
        assert bloquear(a)
        assert not bloquear(b)
        soltar(a)
        assert bloquear(b)
        soltar(b)


def test_otro_proceso_con_el_turno_hace_esperar(tmp_path):
    codigo = (f"import sys, time; sys.path.insert(0, {str(client.__file__).rsplit('jobbot', 1)[0]!r})\n"
              "from jobbot.llm import cola\n"
              f"cola.COLA_FILE = __import__('pathlib').Path({str(cola.COLA_FILE)!r})\n"
              "with cola.turno():\n    print('cogido', flush=True)\n    time.sleep(1)\n")
    otro = subprocess.Popen([sys.executable, "-c", codigo], stdout=subprocess.PIPE, text=True)
    try:
        assert otro.stdout.readline().strip() == "cogido"
        avisos = []
        cola.aviso.set(avisos.append)
        inicio = time.monotonic()
        with cola.turno():
            esperado = time.monotonic() - inicio
        assert esperado > 0.5 and avisos[0] == cola.MENSAJE_ESPERA and avisos[-1] == cola.MENSAJE_TURNO
    finally:
        cola.aviso.set(None)
        otro.wait(10)


def test_una_tarea_que_espera_turno_lo_dice_y_se_puede_cancelar():
    ocupado, soltar = threading.Event(), threading.Event()

    def otra():
        with cola.turno():
            ocupado.set()
            soltar.wait(10)

    hilo = threading.Thread(target=otra)
    hilo.start()
    ocupado.wait(5)

    def esperar_turno(informar):
        with cola.turno():
            return "nunca"

    tarea_id = tareas.lanzar("adaptar_rapido", esperar_turno)  # una que se puede cancelar
    for _ in range(200):
        if cola.MENSAJE_ESPERA in infra_tareas.obtener(tarea_id)["mensajes"]:
            break
        time.sleep(0.01)
    assert cola.MENSAJE_ESPERA in infra_tareas.obtener(tarea_id)["mensajes"]
    infra_tareas.cancelar(tarea_id)
    assert tareas.esperar(tarea_id, 5)["estado"] == "cancelada"  # deja de esperar: no se queda colgada
    soltar.set()
    hilo.join(5)
    with cola.turno():  # y no se ha quedado con el turno
        pass


def test_un_fallo_del_cerrojo_que_no_es_ocupado_no_deja_el_turno_colgado(monkeypatch):
    import errno
    import os

    if os.name == "nt":
        import msvcrt as modulo
        nombre = "locking"
    else:
        import fcntl as modulo
        nombre = "flock"
    original = getattr(modulo, nombre)

    def falla(*a, **k):
        raise OSError(errno.ENOLCK, "sin cerrojos")

    monkeypatch.setattr(modulo, nombre, falla)
    with pytest.raises(OSError):
        with cola.turno():
            pass
    monkeypatch.setattr(modulo, nombre, original)
    with cola.turno():  # el turno del proceso quedó libre
        pass


def test_ollama_deja_el_modelo_cargado(monkeypatch):
    """D68: cada llamada pide a Ollama que mantenga el modelo en memoria (sin recargarlo y con la caché del prompt)."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    enviados = []
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: enviados.append(k["json"]) or _Resp())
    client.claude_json("s", "u")
    assert enviados[0]["keep_alive"] == client.OLLAMA_KEEP_ALIVE
