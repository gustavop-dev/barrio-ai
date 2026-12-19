"""Fixed DOM steps on ONE member's message box: a first private message to a 1st-degree connection (owner's decision of
2026-12-18; until then nothing here existed and no message could leave, INB-08). No caller-supplied selectors, URLs or
scripts: the caller gives a profile path, and for a send the text and the thread state it expects.

How the box is opened, and why this way: her profile page (/in/<id>/) is loaded as a person would, and the ONE visible
«Enviar mensaje» control of its top card is clicked. That page is the only one that says her degree next to the control
that writes to her, and it is the same kind of navigation the service already does for a job (solicitudes.py). The
messaging URLs were not used: an existing thread's needs its thread id (and there is none before a first message), and
the compose URL's parameters are something this code would have to invent.

NOTHING BELOW HAS BEEN OBSERVED ON A REAL ACCOUNT. Every selector and wording is ASSUMED, NOT a claim about real markup:
they come from LinkedIn's long-standing messaging overlay and may all be wrong on the server-driven pages the account
gets today. They live in one place (ASSUMED, below) so they are corrected from what `probe` returns on the real account.
Until then the send stays off (ajustes.Settings.messages). Wrong selectors fail closed: a control that is missing or
repeated refuses, and a thread that cannot be read is never taken for an empty one (`hints`).

Two operations (cuenta.Account._send_message runs them under the account's lock, stop flag, pacing and budgets):
- probe: opens the box and describes it. Types nothing, sends nothing. Opening a thread may mark her unread messages as
  read, as it does for a person; the caller should know from the inbox reads that there are none.
- ready + send: checks the screen and the thread against the caller's expectation, types the text, clicks send ONCE and
  then looks for the text as the thread's last outgoing message. Not seen = the caller is told it is uncertain: never a
  success, never a second click.

Message contents never leave the page: the text typed and the thread's last message are compared inside it, and the
digest carries tags, roles, labels and classes, with text only for buttons and times.
"""
import hashlib
import random
import re
from urllib.parse import unquote, urlsplit

from . import pagina

TIMEOUT = 5000
SLOW = 15000  # the profile hydrates and the box opens slower on the production server (solicitudes.SLOW)
TYPING_MS = 12000  # a whole text is typed within about this long, so the call fits the backend's wait
KEY_MS = (25, 110)  # per key, before jitter
PROFILE_ID = re.compile(r'ACo[A-Za-z0-9_\-]{10,100}')

# --- ASSUMED, NOT a claim about real markup: correct these from the probe's digest, nothing else needs to change ---------
ASSUMED = {
    # The profile's top card: the first section of the main column that holds her name.
    'top': 'main section',
    # Her degree next to the name («· 1er», «1st»): only its first digit is read.
    'degree': '.dist-value',
    # The control that opens her message box, by its accessible name or its text.
    'message': r'^(enviar mensaje|mensaje|message)\b',
    # What a profile that cannot be written to shows instead.
    'connect': r'^(conectar|connect|invita a .{1,80} a conectar|invite .{1,80} to connect)\b',
    # The open conversation: a bubble over the page.
    'box': '.msg-overlay-conversation-bubble',
    # The text box inside it.
    'composer': '[contenteditable="true"][role="textbox"]',
    # Its send control.
    'send': 'button[type="submit"]',
    # The thread: its list, one item per message, the items of the other person, and where an item keeps its text.
    'list': '.msg-s-message-list',
    'event': '.msg-s-event-listitem',
    'theirs': '.msg-s-event-listitem--other',
    'body': '.msg-s-event-listitem__body',
    # What closes the bubble.
    'close': r'^(cerrar (tu|la) conversaci[oó]n|close your conversation)\b',
    # A wall instead of a box: a dialog that sells InMail or Premium.
    'dialog': '[role="dialog"], dialog[open], .artdeco-modal',
    'inmail': r'\binmail\b',
    'premium': r'\bpremium\b',
}

# Runs in the page. Counts, states and directions only: the texts compared (`text`) never come back.
LOOK = """(a) => {
  const shown = e => !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
  const name = e => norm(e.getAttribute('aria-label')) || norm(e.innerText);
  const all = (root, sel) => root ? [...root.querySelectorAll(sel)] : [];
  const top = all(document, a.top).find(s => s.querySelector('h1')) || null;
  const badges = all(top, a.degree).filter(shown);
  const controls = all(top, 'button, a').filter(shown);
  const message = controls.filter(e => new RegExp(a.message, 'i').test(name(e)));
  const connect = controls.filter(e => new RegExp(a.connect, 'i').test(name(e)));
  const boxes = all(document, a.box).filter(shown);
  const composers = all(document, a.composer).filter(shown);
  const dialogs = all(document, a.dialog).filter(shown);
  const selling = norm(dialogs.map(d => d.innerText).join(' ')).slice(0, 4000);
  const box = boxes.length === 1 ? boxes[0] : null;
  const inside = all(box, a.composer).filter(shown);
  const composer = inside.length === 1 ? inside[0] : null;
  const sends = all(box, a.send).filter(shown);
  const events = all(box, a.event);
  const mine = events.filter(e => !e.matches(a.theirs));
  const text = a.text == null ? null : norm(a.text);
  const said = e => norm((e.querySelector(a.body) || e).innerText);
  const rows = events.map(e => {
    const t = e.querySelector('time');
    return {from: e.matches(a.theirs) ? 'member' : 'me',
            at: t ? (t.getAttribute('datetime') || norm(t.innerText)).slice(0, 40) : ''};
  });
  const hints = all(box, 'li, time, [role="listitem"]').filter(e => !e.closest(a.event) && !e.closest('form'));
  return {
    where: location.pathname.split('/').slice(0, 2).join('/'),
    top: top ? 1 : 0,
    badges: badges.length,
    degree: badges.length === 1 ? norm(badges[0].innerText).slice(0, 12) : '',
    buttons: message.length,
    connect: connect.length,
    boxes: boxes.length,
    composers: composers.length,
    in_box: inside.length,
    dialogs: dialogs.length,
    wall: new RegExp(a.inmail, 'i').test(selling) ? 'inmail' : new RegExp(a.premium, 'i').test(selling) ? 'premium' : '',
    lists: all(box, a.list).length,
    sends: sends.length,
    enabled: sends.length === 1 ? !(sends[0].disabled || sends[0].getAttribute('aria-disabled') === 'true') : null,
    empty: composer ? norm(composer.innerText) === '' : null,
    typed: composer && text !== null ? norm(composer.innerText) === text : null,
    messages: rows.length,
    from_me: mine.length,
    from_member: rows.length - mine.length,
    last: rows.length ? rows[rows.length - 1].from : null,
    last_mine: mine.length && text !== null ? said(mine[mine.length - 1]) === text : null,
    events: rows.slice(-20),
    hints: hints.length,
  };
}"""

# Runs in the page: the ONE visible control of a kind, or null (none, or more than one). `which`: message (the top
# card's control), composer, send, or close (the n-th open bubble's own).
PICK = """([a, which, n]) => {
  const shown = e => !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
  const name = e => norm(e.getAttribute('aria-label')) || norm(e.innerText);
  const all = (root, sel) => root ? [...root.querySelectorAll(sel)] : [];
  const boxes = all(document, a.box).filter(shown);
  let found = [];
  if (which === 'message') {
    const top = all(document, a.top).find(s => s.querySelector('h1')) || null;
    found = all(top, 'button, a').filter(shown).filter(e => new RegExp(a.message, 'i').test(name(e)));
  } else if (which === 'close') {
    found = all(boxes[n || 0] || null, 'button').filter(shown).filter(e => new RegExp(a.close, 'i').test(name(e)));
  } else if (boxes.length === 1) {
    found = all(boxes[0], which === 'composer' ? a.composer : a.send).filter(shown);
  }
  return found.length === 1 ? found[0] : null;
}"""

# Runs in the page after the click on the top card's control: something answered it.
OPENED = """(a) => {
  const shown = e => !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  return [a.box, a.dialog].some(sel => [...document.querySelectorAll(sel)].some(shown)) || !location.pathname.startsWith('/in/');
}"""

# Runs in the page, for the probe only: what the markup looks like, so the ASSUMED selectors can be corrected. Per
# element: depth, tag, role, accessible name, test ids, classes, type, state. Text only for buttons, button-like links
# and times, cut short; nothing at all of a list item's own text (a message is one) or of a paragraph.
DIGEST = """(a) => {
  const shown = e => !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
  const cut = (s, n) => norm(s).slice(0, n);
  const TAGS = ['BUTTON', 'A', 'FORM', 'TEXTAREA', 'INPUT', 'TIME', 'UL', 'OL', 'LI', 'H1', 'H2', 'H3', 'SECTION', 'HEADER',
                'FOOTER', 'ASIDE', 'DIALOG'];
  const IDS = ['data-testid', 'data-test-id', 'data-view-name', 'data-control-name', 'componentkey'];
  const degree = /^\\s*·?\\s*[123]\\s*(er|st|nd|rd|º|\\.º|°)?\\+?\\s*$/;
  const node = (e, root) => {
    let depth = 0;
    for (let p = e; p && p !== root; p = p.parentElement) depth++;
    const out = {d: depth, tag: e.tagName.toLowerCase()};
    const item = !!e.closest('li, [role="listitem"]');
    const put = (k, v) => { if (v) out[k] = v; };
    put('role', cut(e.getAttribute('role'), 40));
    if (!item || e.tagName === 'BUTTON') put('label', cut(e.getAttribute('aria-label'), 80));
    for (const k of IDS) put(k, cut(e.getAttribute(k), 80));
    put('class', cut(typeof e.className === 'string' ? e.className : '', 160));
    put('type', cut(e.getAttribute('type'), 20));
    if (e.getAttribute('contenteditable')) out.editable = e.getAttribute('contenteditable');
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') out.disabled = true;
    if (!shown(e)) out.hidden = true;
    const buttonish = e.tagName === 'BUTTON' || e.getAttribute('role') === 'button';
    if (e.tagName === 'TIME') { put('text', cut(e.innerText, 40)); put('datetime', cut(e.getAttribute('datetime'), 40)); }
    else if (buttonish && !item) put('text', cut(e.innerText, 40));
    else if (!e.children.length && degree.test(e.innerText || '')) { out.degree_like = true; put('text', cut(e.innerText, 12)); }
    return out;
  };
  const digest = root => {
    const out = [];
    for (const e of [root, ...root.querySelectorAll('*')]) {
      const marked = e.hasAttribute('role') || e.hasAttribute('aria-label') || e.hasAttribute('contenteditable') ||
        IDS.some(k => e.hasAttribute(k)) || (!e.children.length && degree.test(e.innerText || ''));
      if (e === root || TAGS.includes(e.tagName) || marked) out.push(node(e, root));
      if (out.length >= 150) break;
    }
    return out;
  };
  const all = sel => [...document.querySelectorAll(sel)];
  // The top card as ASSUMED finds it; when it does not, whatever is around the page's first heading.
  const h1 = document.querySelector('main h1') || document.querySelector('h1');
  const top = all(a.top).find(s => s.querySelector('h1')) ||
    (h1 ? h1.closest('section') || (h1.parentElement && h1.parentElement.parentElement) || h1.parentElement : null);
  // Wherever a text box is, whatever the ASSUMED selectors say: its nearest ancestor that also holds a button.
  const around = [];
  for (const e of all('[contenteditable="true"], [role="textbox"], textarea').filter(shown)) {
    let p = e.parentElement;
    for (let i = 0; i < 10 && p && !(p.querySelector('button') && p.querySelectorAll('*').length > 12); i++) p = p.parentElement;
    for (let i = 0; i < 4 && p && p.parentElement && p.parentElement.querySelectorAll('*').length <= 400; i++) p = p.parentElement;
    if (p && !around.includes(p) && !around.some(r => r.contains(p))) around.push(p);
  }
  return {
    top: top ? digest(top) : [],
    boxes: all(a.box).filter(shown).slice(0, 3).map(digest),
    editables: around.slice(0, 3).map(digest),
    dialogs: all(a.dialog).filter(shown).slice(0, 2).map(digest),
  };
}"""


class Changed(Exception):
    """The screen is not the one this code knows (a control missing or repeated, something unexpected on it): a failure
    of ours to recognize it, never LinkedIn pushing back. The message says what was counted."""


class Refusal(Exception):
    """The screen was read and the message must not be sent: `code` says which rule (servicio.MESSAGE_KINDS)."""

    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code


def member_key(path):
    """What the store keeps of who a message went to: a hash of the profile path's identifier, never the identifier."""
    ident = unquote(path.strip('/').split('/')[-1]).casefold()
    return hashlib.sha256(ident.encode()).hexdigest()[:32]


def degree(text):
    found = re.match(r'\s*·?\s*([123])', text or '')
    return int(found.group(1)) if found else None


def thread(state):
    return {'exists': bool(state['messages']), 'messages': state['messages'], 'from_me': state['from_me'],
            'from_member': state['from_member'], 'last': state['last'], 'events': state['events']}


class Conversation:
    def __init__(self, page, path, rand=random.uniform):
        self.page, self.tab, self.path, self.rand = page, page.tab, path, rand
        self.state = None  # the last look at the screen
        self.clicked = False  # the top card's control was clicked: the page may hold her box now
        self.typed = False  # something was typed in the composer

    # --- looking ---------------------------------------------------------------------------------------------------------
    async def guard(self, moved=False):
        """Stop when LinkedIn pushed back (the existing guard: a login or checkpoint path, the cookie gone, 429/999 on
        the page's own calls). Before the click, any other page than her profile is a changed screen."""
        why = await self.page.trouble()
        if why:
            raise pagina.Stop(why, session=pagina.lost_session(why))
        if moved:
            return
        asked = unquote(self.path).casefold().strip('/')
        landed = unquote(urlsplit(self.tab.url).path).casefold().strip('/')
        # A profile id redirects to her public address; a public one must stay where it was asked.
        if not landed.startswith('in/') or landed.count('/') != 1 \
                or not (landed == asked or PROFILE_ID.fullmatch(self.path.strip('/').split('/')[-1])):
            raise Changed('La página no es el perfil pedido.')

    async def look(self, text=None):
        self.state = await self.tab.evaluate(LOOK, {**ASSUMED, 'text': text})
        return self.state

    async def pick(self, which, n=0):
        return (await self.tab.evaluate_handle(PICK, [ASSUMED, which, n])).as_element()

    # --- opening ---------------------------------------------------------------------------------------------------------
    async def open(self, lenient=False):
        """Her profile, then her message box, checked. Raises Changed, Refusal or pagina.Stop; self.state is the last
        look either way. `lenient` (the probe): a failed check does not end the visit while the box can still be opened
        (opening it sends nothing), so one probe shows the whole screen; the first failure is raised at the end."""
        problem = None

        def fail(exc):
            nonlocal problem
            if not lenient:
                raise exc
            problem = problem or exc

        await self.tab.goto(pagina.ORIGIN + self.path, wait_until='domcontentloaded', timeout=30000)
        await self.guard()
        try:
            await self.tab.locator(f'{ASSUMED["top"]} h1').first.wait_for(state='visible', timeout=SLOW)
        except Exception:
            pass  # judged below: no top card is a changed screen
        await self.guard()
        state = await self.look()
        if state['boxes']:
            # LinkedIn reopens the bubbles left open on the last page: hers must be the only one.
            closed = await self.close()
            if not closed or (await self.look())['boxes']:
                fail(Changed(f'Ya había {state["boxes"]} conversaciones abiertas en la página y no se pudieron cerrar.'))
            state = self.state
        first = degree(state['degree'])
        if not state['top']:
            fail(Changed('No se reconoce la cabecera del perfil.'))
        elif first is None:
            fail(Changed(f'No se reconoce el grado de conexión ({state["badges"]} marcas).'))
        elif first != 1:
            fail(Refusal('message_degree', f'No es una conexión de primer grado (grado {first}); no se envió nada.'))
        if state['buttons'] != 1:
            if not state['buttons'] and state['connect']:
                raise problem or Refusal('message_wall', 'El perfil ofrece conectar y no un mensaje; no se envió nada.')
            raise problem or Changed('No hay exactamente un control «Enviar mensaje» en la cabecera del perfil '
                                     f'({state["buttons"]}).')
        button = await self.pick('message')
        if button is None:
            raise problem or Changed('El control «Enviar mensaje» cambió mientras se leía.')
        self.clicked = True
        await button.click(timeout=TIMEOUT)
        try:
            # The probe waits less: with a wrong selector nothing ever «opens», and it must still have time to describe.
            await self.tab.wait_for_function(OPENED, arg=ASSUMED, timeout=TIMEOUT + 3000 if lenient else SLOW)
        except Exception:
            if not lenient:
                raise
            problem = problem or Changed('Nada se abrió tras pulsar «Enviar mensaje».')
        await self.guard(moved=True)
        # The bubble draws its thread a moment after it appears; the composer is the last thing in it.
        try:
            await self.tab.locator(f'{ASSUMED["box"]} {ASSUMED["composer"]}').first.wait_for(state='visible', timeout=TIMEOUT)
        except Exception:
            pass  # judged below
        await self.tab.wait_for_timeout(int(self.rand(600, 1400)))
        state = await self.look()
        if problem:
            raise problem
        return self.check(state)

    def check(self, state):
        """The box as a send needs it: no wall, one bubble, one composer, one list, one send control."""
        if state['wall']:
            raise Refusal('message_wall', f'LinkedIn muestra un muro de {"InMail" if state["wall"] == "inmail" else "Premium"} '
                                          'en vez del cuadro de mensaje; no se envió nada.')
        if state['where'] != '/in':
            raise Changed(f'El control llevó a otra página ({state["where"]}) en vez de abrir la conversación sobre el perfil.')
        if state['boxes'] != 1:
            raise Changed(f'No hay exactamente una conversación abierta ({state["boxes"]}; {state["dialogs"]} diálogos).')
        if state['in_box'] != 1 or state['composers'] != 1:
            raise Changed(f'No hay exactamente un cuadro de texto ({state["in_box"]} en la conversación, '
                          f'{state["composers"]} en la página).')
        if state['lists'] != 1:
            raise Changed(f'No se reconoce la lista de mensajes de la conversación ({state["lists"]}).')
        if state['sends'] != 1:
            raise Changed(f'No hay exactamente un control de enviar ({state["sends"]}).')
        return state

    def expected(self, state, expect, count):
        """The thread as the caller said it would be. Anything of hers in it, and it is hers to answer: not this code's."""
        if state['from_member']:
            raise Refusal('message_thread', f'Ella ya escribió en la conversación ({state["from_member"]} mensajes suyos, '
                                            f'{state["from_me"]} de la cuenta); no se envió nada.')
        if state['from_me'] != count:
            raise Refusal('message_thread', f'La conversación tiene {state["from_me"]} mensajes de la cuenta y se esperaban '
                                            f'{count}; no se envió nada.')
        if expect == 'empty' and state['hints']:
            # Fail closed: a thread this code cannot read must never pass for an empty one.
            raise Changed(f'La conversación parece tener contenido que no se reconoce como mensajes ({state["hints"]} señales).')

    # --- the probe ---------------------------------------------------------------------------------------------------------
    async def probe(self, sending):
        """What is on screen, for whoever corrects the selectors. Never raises for a screen it does not know: that is
        the answer (`refusal`, `reason`). Types nothing; clicks only what opens and closes the box."""
        code = reason = ''
        try:
            await self.open(lenient=True)
        except Refusal as exc:
            code, reason = exc.code, str(exc)
        except Changed as exc:
            code, reason = 'message_screen', str(exc)
        state = self.state or await self.look()
        if self.clicked:
            state = await self.look()
        digest = await self.tab.evaluate(DIGEST, ASSUMED)
        closed = await self.close()
        return {'degree': degree(state['degree']), 'button': state['buttons'], 'opened': state['boxes'] == 1,
                'wall': state['wall'] or ('connect' if not state['buttons'] and state['connect'] else ''),
                'thread': thread(state), 'composer': {'count': state['in_box'], 'empty': state['empty']},
                'send': {'count': state['sends'], 'enabled': state['enabled']},
                'counts': {k: state[k] for k in ('top', 'badges', 'connect', 'boxes', 'composers', 'dialogs', 'lists', 'hints')},
                'where': state['where'], 'refusal': code, 'reason': reason, 'sending': bool(sending), 'closed': closed,
                'digest': digest}

    # --- the send ----------------------------------------------------------------------------------------------------------
    def delay(self, length):
        """Milliseconds per key: a person's uneven pace, quicker for a long text so it all fits TYPING_MS."""
        return int(min(max(TYPING_MS / max(length, 1), KEY_MS[0]), KEY_MS[1]) * self.rand(0.8, 1.2))

    async def ready(self, text, expect, count):
        """Open, check, type. Returns the send control, not clicked: nothing has left yet."""
        state = await self.open()
        self.expected(state, expect, count)
        if state['empty'] is not True:
            raise Refusal('message_draft', 'El cuadro de texto ya tenía algo escrito; no se envió nada.')
        composer = await self.pick('composer')
        if composer is None:
            raise Changed('El cuadro de texto cambió mientras se leía.')
        await composer.click(timeout=TIMEOUT)
        self.typed = True
        for i, line in enumerate(text.split('\n')):
            if i:
                await self.tab.keyboard.press('Shift+Enter')  # a bare Enter may send (the account's own setting)
                await self.tab.wait_for_timeout(int(self.rand(200, 500)))
            if line:
                await self.tab.keyboard.type(line, delay=self.delay(len(text)))
        await self.tab.wait_for_timeout(int(self.rand(500, 1200)))
        await self.guard(moved=True)
        state = self.check(await self.look(text))
        self.expected(state, 'last_from_me', count)  # she may have written while the text was typed
        if state['typed'] is not True:
            raise Changed('El texto escrito en el cuadro no coincide con el pedido.')
        if state['enabled'] is not True:
            raise Changed('El control de enviar no se activó con el texto escrito.')
        button = await self.pick('send')
        if button is None:
            raise Changed('El control de enviar cambió mientras se leía.')
        return button

    async def send(self, button, text, count):
        """ONE click, then the proof: the text is the thread's last outgoing message, one more than before, and the
        composer is empty again. Anything else raises, and the caller reports an uncertain write."""
        await button.click(timeout=TIMEOUT)
        await self.tab.wait_for_function(
            f'(a) => {{ const s = ({LOOK})(a); return s.last_mine === true && s.from_me === a.count + 1 && s.empty === true; }}',
            arg={**ASSUMED, 'text': text, 'count': count}, timeout=SLOW)
        await self.guard(moved=True)
        state = await self.look(text)
        if state['last_mine'] is not True or state['from_me'] != count + 1:
            raise Changed('El mensaje no quedó como el último de la cuenta en la conversación.')
        self.typed = False
        return {'sent': True, 'ordinal': count + 1, 'thread': thread(state), 'closed': await self.close()}

    # --- leaving the page as a person would ----------------------------------------------------------------------------
    async def close(self):
        """Close every open bubble by its own close control. True when none is left. Never raises."""
        try:
            for _ in range(3):
                button = await self.pick('close')
                if button is None:
                    break
                await button.click(timeout=TIMEOUT)
                await self.tab.wait_for_timeout(400)
            return not (await self.tab.evaluate(LOOK, {**ASSUMED, 'text': None}))['boxes']
        except Exception:
            return False

    async def tidy(self):
        """After a failure before the click on send: take back what was typed (LinkedIn keeps a draft per thread, and a
        later message would be typed after it) and close the box. Never raises; a draft left behind refuses the next
        send by itself (`message_draft`)."""
        try:
            composer = await self.pick('composer') if self.typed else None
            if composer is not None:
                await composer.click(timeout=TIMEOUT)
                await self.tab.keyboard.press('Control+A')
                await self.tab.keyboard.press('Backspace')
                self.typed = False
        except Exception:
            pass
        if self.clicked:
            return await self.close()
        return True
