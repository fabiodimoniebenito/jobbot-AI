"""
jobbot: pipeline semiautomático de candidaturas.

  scan   -> lee alertas de empleo de Gmail (etiqueta) y puntúa; las que encajan quedan "aptas"
  preparar -> genera CV (PDF) y carta de las ofertas aptas que elijas
  add    -> una oferta suelta (URL, archivo de texto o texto pegado): puntúa y, si encaja, prepara CV y carta
  completar -> pega la descripción de una oferta que llegó sin requisitos y prepara su borrador
  review -> te enseña cada borrador y TÚ decides si se envía (nunca envía solo)
  list   -> muestra pendientes y registro
  sync-cv -> actualiza cv_base.json desde el PDF del CV maestro
  migrar -> pasa los datos antiguos (JSON) a data/jobbot.db; una sola vez
  radar  -> ejecuta las búsquedas activas (Adzuna) o crea/lista búsquedas
  web    -> arranca la API en http://127.0.0.1:8000 (documentación en /docs)
  cvs    -> lista los CVs guardados, o borra uno (cvs borrar <id>)
  instalar -> descarga el navegador (Chromium) con el que se hace el PDF del CV

Nada se envía sin tu aprobación explícita en `review`.
"""
import argparse
import os
import sys
from pathlib import Path

from jobbot.config import CV_FILE, DB_FILE, LOG_FILE, MASTER_CV, MODO_DEMO, OFFERS_HTML, secretos_en_entorno
from jobbot.domain.cv import CV
from jobbot.infra import busquedas, cvs, empresas
from jobbot.infra.cvs import sincronizar_maestro
from jobbot.infra.fuentes import adzuna, ats, jooble
from jobbot.infra.gmail import GmailError
from jobbot.infra.master_cv import sync_cv
from jobbot.infra.migracion import MigracionError, falta_migrar, migrar
from jobbot.infra.storage import pendientes, por_estado, render_offers_html
from jobbot.infra.web import fetch_page
from jobbot.services.pipeline import APTA, SIN_DESCRIPCION, completar, preparar, process_text
from jobbot.services.radar import NUEVA, ejecutar_activas, ubicar
from jobbot.services.review import review
from jobbot.services import gmail as servicio_gmail


def _leer(f: str) -> str:
    """URL, ruta a un .txt o el texto tal cual."""
    if f.startswith("http"):
        text = fetch_page(f) or sys.exit("No pude leer esa web (suelen bloquearlo). Pega el texto de la oferta en un .txt.")
        return f"URL: {f}\n\n{text}"
    if Path(f).exists():
        return Path(f).read_text(encoding="utf-8")
    return f


def _radar(args):
    if args.lista:
        for b in busquedas.listar():
            estado = "activa" if b["activa"] else "pausada"
            print(f'{b["id"]:>3}  {b["nombre"]}  ({b["palabras"]}; {b["lugar"] or "-"}, {b["pais"]}; {estado}; '
                  f'última: {b["ultima_ejecucion"] or "nunca"})')
        for e in empresas.listar():
            print(f'  E{e["id"]:<3} {e["nombre"]}  ({e["ats"]}: {e["token"]}; {"activa" if e["activa"] else "pausada"}; '
                  f'última: {e["ultima_ejecucion"] or "nunca"})')
        return
    if args.empresa:
        try:  # URL que no es de ninguna plataforma conocida, o empresa ya en la lista
            plataforma, token = ats.identificar(args.empresa)
            i = empresas.crear({"nombre": args.nombre or ats.nombre_sugerido(plataforma, token), "ats": plataforma,
                                "token": token})
        except ValueError as ex:
            sys.exit(str(ex))
        print(f"Empresa {i} añadida ({plataforma}: {token}). "
              "Se consultará al ejecutar py jobbot.py radar (con tus búsquedas activas).")
        return
    if args.nueva:
        if not args.palabras:
            sys.exit("Indica --palabras para la búsqueda.")
        pais = args.pais.lower()
        cubren = {"adzuna": pais in adzuna.PAISES, "jooble": jooble.configurada(pais)}
        if not any(cubren[f] for f in args.fuentes):
            sys.exit(f"Ninguna fuente elegida cubre '{pais}': Adzuna cubre {', '.join(sorted(adzuna.PAISES))}; "
                     f"Jooble, los países con clave en JOOBLE_CLAVES ({', '.join(jooble.paises()) or 'ninguno'}).")
        i = busquedas.crear({"nombre": args.nueva, "palabras": args.palabras, "pais": pais, "lugar": args.lugar,
                             "radio_km": args.radio, "remoto": args.remoto, "fuentes": args.fuentes})
        print(f"Búsqueda {i} creada. Ejecútala con: py jobbot.py radar")
        return
    if args.ubicar:
        print(ubicar(informar=lambda mensaje=None, progreso=None: mensaje and print(mensaje)))
        return
    if not busquedas.listar(solo_activas=True):
        sys.exit('No hay búsquedas activas. Crea una: py jobbot.py radar --nueva "Java Madrid" --palabras "java junior" '
                 "--lugar Madrid --radio 30")
    ejecutar_activas(informar=lambda mensaje=None, progreso=None: mensaje and print(mensaje))


def instalar_chromium(sin_preguntar: bool = False):
    """El Chromium sin ventana de Playwright (D91): el mismo comando que en la documentación, con este Python."""
    from jobbot.infra.pdf import chromium_disponible

    if chromium_disponible():
        print("Chromium ya está instalado: jobbot puede hacer el PDF del CV.")
        return
    pregunta = "Se descargan unos 150 MB de Chromium (Playwright). ¿Seguir? [s/N] "
    if not sin_preguntar and input(pregunta).strip().lower() != "s":
        sys.exit("No se ha descargado nada.")
    import subprocess

    r = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=False)
    sys.exit(r.returncode or None)


def borrar_cv(cv_id: int):
    """Solo en la CLI y en la web: el agente no puede borrar (D90)."""
    try:
        cv = cvs.obtener(cv_id)
        if input(f'¿Borrar el CV {cv_id}, "{cv["nombre"]}"? No se puede deshacer. [s/N] ').strip().lower() != "s":
            sys.exit("No se ha borrado nada.")
        cvs.borrar(cv_id)
    except ValueError as ex:
        sys.exit(str(ex))
    print("CV borrado.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scan")
    sc.add_argument("--todos", action="store_true", help="procesa también los correos ya leídos de la etiqueta")
    a = sub.add_parser("add")
    a.add_argument("fuente", help="URL, ruta a un .txt, o el texto de la oferta entre comillas")
    pr = sub.add_parser("preparar", help="CV y carta de ofertas aptas (ids de list) o de todas con --todas")
    pr.add_argument("ids", nargs="*", help="los 8 caracteres que enseñan list y ofertas.html")
    pr.add_argument("--todas", action="store_true", help="todas las aptas, de mayor a menor puntuación")
    pr.add_argument("--forzar", action="store_true", help="prepara aunque la oferta parezca cerrada (D71)")
    co = sub.add_parser("completar", help="descripción completa para una oferta en 'falta descripción'")
    co.add_argument("id", help="los 8 caracteres que enseñan list y ofertas.html")
    co.add_argument("fuente", help="URL, ruta a un .txt, o el texto de la oferta entre comillas")
    sub.add_parser("review")
    sy = sub.add_parser("sync-cv", help="actualiza cv_base.json desde el PDF del CV maestro (sin --aplicar solo muestra el diff)")
    sy.add_argument("--aplicar", action="store_true")
    sub.add_parser("list")
    ra = sub.add_parser("radar", help="ejecuta las búsquedas activas; --nueva para crear una, --lista para verlas")
    ra.add_argument("--lista", action="store_true", help="muestra las búsquedas")
    ra.add_argument("--nueva", metavar="NOMBRE", help="crea una búsqueda (con --palabras, --pais...)")
    ra.add_argument("--palabras", help='p. ej. "java junior"')
    ra.add_argument("--pais", default="es", help="código de país (es, ch, gb...; Adzuna no tiene Irlanda, Jooble sí)")
    ra.add_argument("--fuentes", nargs="+", choices=["adzuna", "jooble"], default=["adzuna"],
                    help="de dónde traer las ofertas (por defecto adzuna)")
    ra.add_argument("--lugar", help="ciudad o región")
    ra.add_argument("--radio", type=int, help="km alrededor del lugar")
    ra.add_argument("--remoto", action="store_true", help="solo ofertas en remoto")
    ra.add_argument("--empresa", metavar="URL",
                    help="vigila la página de empleo de una empresa (Greenhouse, Lever, Ashby, Personio o Teamtailor)")
    ra.add_argument("--nombre", help="nombre de la empresa (con --empresa; si no, sale de la URL)")
    ra.add_argument("--ubicar", action="store_true", help="pone en el mapa las ofertas que solo traen ciudad en texto")
    cv = sub.add_parser("cvs", help="lista los CVs guardados; `cvs borrar <id>` borra uno (pregunta antes)")
    cv.add_argument("accion", nargs="?", choices=["listar", "borrar"], default="listar")
    cv.add_argument("id", nargs="?", type=int, help="el número que enseña la lista")
    ins = sub.add_parser("instalar", help="descarga el Chromium con el que se hace el PDF del CV (unos 150 MB)")
    ins.add_argument("--si", action="store_true", help="sin preguntar antes de descargar")
    we = sub.add_parser("web", help="arranca la API y la interfaz")
    # PORT lo pone la plataforma donde se publica la demo (Cloud Run y similares); argparse lo convierte solo al usar
    # `web`, así un PORT inválido no rompe los demás comandos
    we.add_argument("--puerto", type=int, default=os.getenv("PORT", "8000"))
    we.add_argument("--host", default="127.0.0.1",
                    help="dónde escucha; otro que no sea este equipo (p. ej. 0.0.0.0) solo en modo demo")
    mi = sub.add_parser("migrar", help="pasa ofertas.json, pendientes.json y vistas.json a data/jobbot.db (no los borra)")
    mi.add_argument("--forzar", action="store_true", help="vacía la base y vuelve a migrar (antes la copia)")
    args = ap.parse_args()

    if args.cmd in ("scan", "add", "preparar", "completar", "review", "list", "radar", "cvs", "web") and falta_migrar():
        sys.exit("Hay datos en el formato antiguo (JSON) y la base está vacía. Ejecuta antes: py jobbot.py migrar")
    if args.cmd in ("scan", "add", "preparar", "completar", "review", "list", "radar", "cvs"):
        if CV is not None:  # cv_base.json es el CV maestro de la tabla cvs; instalado puede no haberlo (D91)
            sincronizar_maestro(CV)

    if args.cmd == "scan":
        try:
            r = servicio_gmail.leer_alertas(args.todos)
        except GmailError as ex:
            sys.exit(str(ex))
        print(f"{r['procesados']} de {r['correos']} correo(s) procesados; {r['ofertas_nuevas']} oferta(s) nuevas, "
              f"{r['aptas']} apta(s).")
    elif args.cmd == "add":
        process_text(_leer(args.fuente), "add", preparar=True)
    elif args.cmd == "preparar":
        ids = [x["huella"] for x in por_estado(APTA)] if args.todas else args.ids
        if not ids:
            sys.exit("Indica ids (py jobbot.py list) o usa --todas.")
        for i, ident in enumerate(ids, 1):
            print(f"[{i}/{len(ids)}]")
            try:
                preparar(ident, forzar=args.forzar)
            except ValueError as ex:  # también OfertaCerrada: se salta sin gastar el modelo
                print(f"  ! {ex}")
    elif args.cmd == "completar":
        try:
            completar(args.id, _leer(args.fuente))
        except ValueError as ex:
            sys.exit(str(ex))
    elif args.cmd == "sync-cv":
        diff = sync_cv(MASTER_CV, CV_FILE, args.aplicar)
        print(diff or "cv_base.json ya coincide con el CV maestro.")
        if diff and not args.aplicar:
            print("\n(solo vista previa; usa --aplicar para escribir cv_base.json)")
    elif args.cmd == "review":
        review()
    elif args.cmd == "list":
        for titulo, filas in (("Borradores para review", pendientes()),
                              ("Aptas (py jobbot.py preparar <id> | --todas)", por_estado(APTA)),
                              ("Nuevas del radar, sin analizar", por_estado(NUEVA)),
                              ("Sin descripción (py jobbot.py completar <id> <descripción>)", por_estado(SIN_DESCRIPCION))):
            print(f"{titulo}: {len(filas)}")
            for p in filas:
                print(f'  {p["huella"][:8]}  {p["puntuacion"] or 0:>3}  {p["puesto"]} @ {p["empresa"]}')
        render_offers_html()  # refleja ediciones de carta.txt
        print(f'\nBase: {DB_FILE}\nRegistro: {LOG_FILE}\nOfertas con enlace y puntuación: {OFFERS_HTML}')
    elif args.cmd == "radar":
        _radar(args)
    elif args.cmd == "cvs":
        if args.accion == "borrar":
            if args.id is None:
                sys.exit("Indica el id del CV: jobbot cvs borrar <id>.")
            borrar_cv(args.id)
        else:
            for c in cvs.listar():
                marcas = ["confirmado" if c["confirmado"] else "sin confirmar"]
                marcas += ["predeterminado"] if c["por_defecto"] else []
                print(f'{c["id"]:>4}  {c["nombre"]} ({", ".join(marcas)})')
    elif args.cmd == "instalar":
        instalar_chromium(args.si)
    elif args.cmd == "web":
        try:
            import uvicorn
        except ImportError:
            sys.exit("La web necesita el extra [web]: pip install \"jobbot[web]\"")
        # sin login (D72): fuera de este equipo solo la demo, que no tiene datos reales ni secretos (D75)
        if args.host not in ("127.0.0.1", "localhost", "::1") and not MODO_DEMO:
            sys.exit("Sin login, la web solo escucha fuera de este equipo en modo demo (JOBBOT_DEMO=1).")
        if MODO_DEMO and (secretos := secretos_en_entorno()):
            # la demo es pública y anónima: una clave en el entorno la podría gastar cualquiera
            sys.exit(f"El modo demo no arranca con secretos en el entorno: {', '.join(secretos)}.")
        uvicorn.run("jobbot.web.app:app", host=args.host, port=args.puerto)
    elif args.cmd == "migrar":
        try:
            print(migrar(args.forzar))
        except MigracionError as ex:
            sys.exit(str(ex))
