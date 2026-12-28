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
it too; it stays out of the terminal and its logs otherwise): counts, states, directions and times of the thread, the
markup digest (tags, roles, classes, and the labels mensajes.DIGEST allows: the labels of her profile's controls
may carry her name), and since 2026-12-28:
- `outline`: what the page is made of, found WITHOUT any ASSUMED selector (mensajes.OUTLINE): headings, the controls
  of the first 1500 px and of whatever is laid over the page, degree marks, text boxes and forms, and whatever looks
  like messaging, each with its six ancestors. It is there even when nothing ASSUMED matched.
- `broad`: the second look (mensajes.Conversation.broad), only when ASSUMED did not find her message control: whether
  there is exactly one control worded as «Message» for this very person and she reads as 1st degree, and, only then,
  what clicking it brought (`outline` and `digest` again, `moved` when it led to another page). `null` when not run.
- `overrides`: the keys <datos>/mensajes-selectores.json corrected for this run.
Never a message's text. Exit code: 0 the screen is the one the send knows; 2 it
is not (`refusal` says why: read the outline and the digest, and correct the selectors, first in
<datos>/mensajes-selectores.json, in mensajes.ASSUMED once proven); 3 hard stop (the account is stopped, has no
session, or LinkedIn pushed back: do not retry, look at it by hand); 4 it did not run (service unreachable or busy, wrong
token, unknown account, out of budget)."""
import json
import os
import time

from linkedin_directo import Cliente, LinkedInError, Uncertain

OK, BROKEN, HALTED, NOT_RUN = 0, 2, 3, 4
HALT_KINDS = ('stopped', 'login')


DECISIONS = {'click': 'un solo control de mensaje de esta persona, leída como de primer grado',
             'none': 'ningún control con nombre de «mensaje» a la vista', 'ambiguous': 'más de un control posible',
             'ambiguous_name': 'su nombre aparece en dos sitios con un control cada uno',
             'none_near_name': 'hay controles de mensaje, pero ninguno junto a su nombre',
             'no_name': 'no se encontró su nombre en la página', 'not_profile': 'la página no es un perfil',
             'other_profiles_in_scope': 'junto al control hay enlaces a perfiles de otras personas',
             'no_degree': 'no hay marca de grado junto a su nombre', 'degree_unclear': 'demasiadas marcas de grado',
             'not_first': 'no se lee como de primer grado', 'late': 'no quedaba tiempo', 'changed': 'la página cambió'}


def short(path):
    """A page's address for the terminal: its first two segments (never a thread's or a member's identifier)."""
    return '/' + '/'.join([p for p in str(path or '').split('/') if p][:2])[:60]


def extra(report):
    """The summary's lines about what 2026-12-28 added. Counts and our own words: the names stay in the file."""
    lines = []
    if report.get('overrides'):
        lines.append('selectores corregidos por el archivo del volumen: ' + ', '.join(map(str, report['overrides'])))
    outline = report.get('outline')
    if not isinstance(outline, dict):
        lines.append('esquema de la página: NO se pudo obtener')
    else:
        page, controls = outline.get('page') or {}, outline.get('controls') or []
        like = sum(1 for c in controls if c.get('message_like'))
        digits = sorted({str(d.get('digit')) for d in outline.get('degrees') or []})
        lines.append(f'esquema (sin selectores supuestos): {page.get("h1")} h1, {page.get("h2")} h2, {page.get("main")} '
                     f'main, {page.get("dialogs")} diálogos, {page.get("iframes")} marcos, {page.get("shadow_hosts")} '
                     f'raíces sombra; {len(controls)} controles descritos de {outline.get("controls_total")} ({like} con '
                     f'nombre de «mensaje»); marcas de grado: {", ".join(digits) or "ninguna"}; cuadros de texto y '
                     f'formularios: {outline.get("fields_total")}; errores del guion: {len(outline.get("errors") or [])}')
    second = report.get('broad')
    if isinstance(second, dict):
        decision = second.get('decision') or ''
        line = (f'segunda mirada (solo en el sondeo): {DECISIONS.get(decision, decision or "no se pudo mirar")} '
                f'[{decision}]; candidatos {second.get("candidates")}, junto a su nombre {second.get("in_scope")}; '
                f'pulsado: {"sí" if second.get("clicked") else "no"}')
        if second.get('clicked'):
            line += ('; llevó a otra página (' + short(second.get('moved')) + '), de vuelta en el perfil: '
                     + ('sí' if second.get('returned') else 'NO') if second.get('moved') else
                     f'; abrió algo sobre el perfil: {"sí" if second.get("opened") else "no"}, cerrado: '
                     f'{"sí" if second.get("closed") else "NO"}')
            line += '; no se escribió nada'
        if second.get('tabs'):
            line += f'; abrió {len(second["tabs"])} pestaña(s), cerradas'
        if second.get('failed'):
            line += f'; falló en {second["failed"]}'
        lines.append(line)
    return lines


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
    for line in extra(report):
        out(line)
    if full:
        out(json.dumps(report, ensure_ascii=False, indent=1))
    if report.get('refusal'):
        out(f'sondeo: la pantalla NO es la que el envío conoce ({report["refusal"]}): {report.get("reason")} -> {path}')
        return BROKEN
    out(f'sondeo: la pantalla es la que el envío conoce -> {path}')
    return OK
