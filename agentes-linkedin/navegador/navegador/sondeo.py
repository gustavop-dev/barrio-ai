"""The message-box probe by hand, through the running service exactly as the backend would call it (Cliente.message_box,
the service's `message` operation, mensajes.py): what ONE member's message box shows, to correct the ASSUMED selectors
before the send is ever switched on.

    python -m navegador mensaje <cuenta> <persona> [--url http://127.0.0.1:8790] [--completo] [--aunque-no-sea-contacto]

`persona` is her public identifier (linkedin.com/in/<this>/) or her profile id (ACo…). It loads her profile, clicks
«Enviar mensaje», reads and closes: nothing is typed and nothing is sent. She may see the profile visit, and opening a
thread with unread messages of hers marks them read, as for a person. The click only happens when she reads as a
1st-degree connection: on anyone else it may open an InMail composer (a Premium account), so it takes
--aunque-no-sea-contacto. It works whatever NAVEGADOR_MENSAJES_ENVIO says: the probe is live once deployed.

Prints a summary and leaves the whole answer in <datos>/sondeos/sondeo-<cuenta>-<fecha>-<hora>.json (--completo prints
it too; it stays out of the terminal and its logs otherwise): counts, states, directions and times of the thread, and
the markup digest (tags, roles, classes, and the labels mensajes.DIGEST allows: the labels of her profile's controls
may carry her name). Never a message's text. Exit code: 0 the screen is the one the send knows; 2 it
is not (`refusal` says why: read the digest and correct mensajes.ASSUMED); 3 hard stop (the account is stopped, has no
session, or LinkedIn pushed back: do not retry, look at it by hand); 4 it did not run (service unreachable or busy, wrong
token, unknown account, out of budget)."""
import json
import os
import time

from linkedin_directo import Cliente, LinkedInError, Uncertain

OK, BROKEN, HALTED, NOT_RUN = 0, 2, 3, 4
HALT_KINDS = ('stopped', 'login')


def run(url, token, account, member, data_dir, out=print, transport=None, full=False, force=False):
    if transport is None:
        from linkedin_directo.servicio import ServiceTransport
        transport = ServiceTransport(url, token, account)
    try:
        report = Cliente(transport).message_box(member, force=force)
    except LinkedInError as exc:
        halted = exc.pause or exc.kind in HALT_KINDS
        out(f'sondeo: no se hizo ({exc.kind}): {exc}')
        if halted:
            out('DETENIDO: no reintentar; revisar a mano (python -m navegador estado).')
        return HALTED if halted else NOT_RUN
    except Uncertain as exc:  # a read is never uncertain; kept so nothing here ever raises to the shell
        out(f'sondeo: sin respuesta: {exc}')
        return NOT_RUN
    folder = data_dir / 'sondeos'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f'sondeo-{account}-{time.strftime("%Y%m%d-%H%M%S")}.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    os.chmod(path, 0o600)
    thread, composer, send = report.get('thread') or {}, report.get('composer') or {}, report.get('send') or {}
    out(f'grado: {report.get("degree")}; controles «Enviar mensaje»: {report.get("button")} (pulsado: '
        f'{"sí" if report.get("clicked") else "no"}); conversación abierta: {"sí" if report.get("opened") else "no"} '
        f'(de quién: {report.get("owner") or "?"}); muro: {report.get("wall") or "ninguno"}')
    out(f'hilo: {thread.get("messages")} mensajes ({thread.get("from_me")} de la cuenta, {thread.get("from_member")} de '
        f'ella, {thread.get("unknown")} sin dirección reconocida; último: {thread.get("last") or "ninguno"}); cuadro de texto: {composer.get("count")} (vacío: '
        f'{composer.get("empty")}); enviar: {send.get("count")} (activo: {send.get("enabled")})')
    out(f'envío en el servicio: {"encendido" if report.get("sending") else "APAGADO"}; conversación cerrada al salir: '
        f'{"sí" if report.get("closed") else "no"}')
    if full:
        out(json.dumps(report, ensure_ascii=False, indent=1))
    if report.get('refusal'):
        out(f'sondeo: la pantalla NO es la que el envío conoce ({report["refusal"]}): {report.get("reason")} -> {path}')
        return BROKEN
    out(f'sondeo: la pantalla es la que el envío conoce -> {path}')
    return OK
