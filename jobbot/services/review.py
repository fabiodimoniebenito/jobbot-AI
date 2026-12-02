"""Revisión humana en consola: nada se envía sin que lo confirmes aquí. Las acciones viven en services/acciones.py."""
import os
import sys

from jobbot.infra.storage import pendientes
from jobbot.services import acciones


def review():
    pending = pendientes()
    if not pending:
        print("No hay borradores pendientes.")
        return
    for p in pending:
        ident = p["huella"]
        p["carta"] = acciones.carta_actual(p)
        carta_file = acciones.ruta_carta(p)
        print("\n" + "=" * 70)
        print(f'{p["puesto"]} @ {p["empresa"]}   |   encaje: {p["puntuacion"]}/100')
        print(f'Motivo: {p["motivo"]}')
        print(f'Enlace: {p["url"] or "-"}   |   Contacto: {p["email_contacto"] or "(sin email)"}')
        if p["huecos"]:
            print("Huecos:", "; ".join(p["huecos"]))
        if p["avisos"]:
            print("AVISOS:", "; ".join(p["avisos"]))
        print(f'\n{p["carta"]}\n\nPDF: {p["pdf"]}\nCarta editable: {carta_file}')
        while True:
            c = input("\n[e] editar carta  [s] enviar  [n] descartar  [m] la envié a mano  [Enter] dejar para luego > ").strip().lower()
            if c == "e":
                if sys.platform == "win32":
                    os.startfile(carta_file)
                input("Edita y guarda carta.txt, luego pulsa Enter para recargarla...")
                p["carta"] = acciones.guardar_carta(ident, acciones.carta_actual(p))["carta"]
                print(f'\n{p["carta"]}')
            elif c == "s":
                if not p["email_contacto"]:
                    print("Esta oferta no tiene email: aplícala tú con el enlace y el PDF, luego pulsa [m].")
                    continue
                if input(f'Confirmar envío a {p["email_contacto"]} (escribe "si"): ').strip().lower() == "si":
                    acciones.enviar(ident, confirmar=True)
                    print("Enviada.")
                    break
            elif c == "n":
                acciones.descartar(ident)
                break
            elif c == "m":
                acciones.enviada_a_mano(ident)
                break
            elif c == "":  # sigue pendiente en la base
                break
