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

What ties a send to HER and to the thread as the caller described it (each fails closed):
- the open bubble's header must name her: a link to the profile the page landed on, or the profile's own heading
  (`owner`); a bubble of someone else that pops up meanwhile is never typed into;
- the thread must say it finished loading (`loading`, `fresh`, two equal looks) before it is believed;
- every message in it must be positively the account's or hers (`mine`, `theirs`): one that is neither refuses;
- the keyboard focus must be inside her composer before and after the typing.

FIRST PROBE ON THE REAL ACCOUNT, 2026-12-28: `message_screen`, «No se reconoce la cabecera del perfil», every count 0
and an empty digest. ASSUMED['top'] matches nothing on today's profile page, and everything else hung from it, so the
answer showed nothing of the real markup. Three things answer that, all below:
- OUTLINE: what the page is made of, found without any ASSUMED selector. Always in the probe's answer.
- the second look (BROAD, Conversation.broad): when ASSUMED does not find her message control, the PROBE looks for it by
  wording alone and clicks it only when there is exactly one, of this very person, read as 1st degree; then it
  describes what the click brought, a whole page included. Never in a send. Types nothing.
- selectors(): the operator's corrections of ASSUMED and BROAD from <datos>/mensajes-selectores.json, read at each
  operation, so a corrected selector needs no build and no restart. For the calibration only.
If the real control leads to a whole messaging page instead of a bubble over the profile, the send as designed here is
wrong: the probe says so (`broad.moved`) and the send is redesigned then, not before it is seen.

WHAT CI DOES NOT EXERCISE: the in-page scripts below (LOOK, PICK, OPENED, DIGEST, VALID, OUTLINE, BROAD_LOOK, BROAD_PICK,
BROAD_OPENED) run only in a real browser. The tests that run in CI replace the page with a fake that answers as those
scripts are meant to; they prove the decisions taken on the scripts' answers, not the scripts. VALID, OUTLINE and the
BROAD_* scripts have never run in any browser: only their syntax was checked.
"""
import hashlib
import json
import random
import re
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import pagina

TIMEOUT = 5000
SLOW = 15000  # the profile hydrates and the box opens slower on the production server (solicitudes.SLOW)
BUDGET = 90.0  # seconds one operation may take in the page (cuenta.Account's own timeout; the backend waits 110 s)
TYPING_MS = 12000  # a whole text is typed within about this long when its length allows
KEY_MS = (20, 110)  # per key, before jitter
KEY_OVERHEAD_MS = 20  # what the driver adds per key on the 1 vCPU server (ASSUMED, generous)
JITTER = (0.8, 1.2)
PROFILE_ID = re.compile(r'ACo[A-Za-z0-9_\-]{10,100}')
OWNERS = ('link', 'name')  # how a bubble's header may name her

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
    # Its header: it must carry a link to her profile or her name as the profile's heading writes it.
    'header': '.msg-overlay-bubble-header',
    # The text box inside it.
    'composer': '[contenteditable="true"][role="textbox"]',
    # Its send control.
    'send': 'button[type="submit"]',
    # The thread: its list, one item per message, and where an item keeps its text.
    'list': '.msg-s-message-list',
    'event': '.msg-s-event-listitem',
    'body': '.msg-s-event-listitem__body',
    # Whose a message is, each said positively: an item that matches neither (or both) refuses. `mine` is a placeholder:
    # the old overlay marked only the other person's items, so until the probe shows how the account's own are marked,
    # a thread that already holds a message of the account is refused.
    'theirs': '.msg-s-event-listitem--other',
    'mine': '.msg-s-event-listitem--self',
    # What a thread with no message yet shows in the list's place (her card): the positive sign of an empty thread.
    'fresh': '.msg-s-profile-card',
    # What the bubble shows while its thread is still loading.
    'loading': '.artdeco-loader, [role="progressbar"]',
    # What closes the bubble.
    'close': r'^(cerrar (tu|la) conversaci[oó]n|close your conversation)\b',
    # A wall instead of a box: a dialog that sells InMail or Premium.
    'dialog': '[role="dialog"], dialog[open], .artdeco-modal',
    'inmail': r'\binmail\b',
    'premium': r'\bpremium\b',
}

# --- The probe's second look (BROAD): used ONLY by `probe`, never by a send -----------------------------------------------
# When ASSUMED does not find her message control, the probe looks for it by wording alone, and clicks it only when the
# page leaves no doubt (Conversation.broad). ASSUMED too: the wordings LinkedIn shows today have not been observed.
BROAD = {
    # The whole accessible name, or the whole text, of the control that writes to her.
    'broad_message': r'^(message|enviar mensaje|mensaje)$',
    # Or how its accessible name starts when it names her («Message Ana», «Enviar mensaje a Ana»).
    'broad_message_label': r'^(message |enviar mensaje a )',
    # A degree mark, whole («· 1st», «1er», «2º», «· 3», «1st degree connection»): its first group is the digit.
    'broad_degree': r'^\s*(?:·\s*)?(?:contacto de |conexión de )?([123])(?:st|nd|rd|er|do|\.?[º°])\+?'
                    r'(?: degree connection| grado)?\s*$|^\s*·\s*([123])\+?\s*$',
}
REGEXES = ('message', 'connect', 'close', 'inmail', 'premium', *BROAD)  # the keys that are wordings, not CSS selectors

# --- Corrections without a new image: <datos>/mensajes-selectores.json ----------------------------------------------------
# For the calibration only: each probe on the real account shows what a key should have been, and a corrected key takes
# effect at the next operation, with no build and no restart of the service (which holds the LinkedIn session). Once the
# selectors are proven they are moved into ASSUMED above and the file is deleted. The file is the operator's, in the
# data volume: no caller of the service can send a selector. Read at each operation; a file that is not exactly a JSON
# object of known keys and short strings refuses the operation (probe and send alike) before anything opens.
OVERRIDES = 'mensajes-selectores.json'
OVERRIDE_BYTES, OVERRIDE_CHARS = 16384, 300


class BadOverrides(Exception):
    """The corrections file exists and cannot be used whole: nothing is opened until someone mends or deletes it."""


def selectors(data):
    """What the steps look for, and which keys the data folder's file corrected: (dict, sorted keys). No file: ASSUMED
    and BROAD as written here. Raises BadOverrides for a file that cannot be read, is not a JSON object, names a key
    this code does not have, or gives one something else than a short one-line string (a wording must also compile)."""
    base = {**ASSUMED, **BROAD}
    if data is None:
        return base, []
    path = Path(data) / OVERRIDES
    try:
        with open(path, 'rb') as handle:
            raw = handle.read(OVERRIDE_BYTES + 1)
    except FileNotFoundError:
        return base, []
    except OSError as exc:
        raise BadOverrides(f'{OVERRIDES} no se pudo leer ({type(exc).__name__})') from None
    if len(raw) > OVERRIDE_BYTES:
        raise BadOverrides(f'{OVERRIDES} pasa de {OVERRIDE_BYTES} bytes')
    try:
        given = json.loads(raw.decode('utf-8'))
    except ValueError:
        raise BadOverrides(f'{OVERRIDES} no es JSON válido') from None
    if not isinstance(given, dict):
        raise BadOverrides(f'{OVERRIDES} debe ser un objeto JSON de clave a texto')
    for key, value in given.items():
        if key not in base:
            raise BadOverrides(f'{OVERRIDES} trae una clave desconocida («{str(key)[:40]}»)')
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise BadOverrides(f'{OVERRIDES}: «{key}» debe ser un texto no vacío y sin espacios alrededor')
        if len(value) > OVERRIDE_CHARS:
            raise BadOverrides(f'{OVERRIDES}: «{key}» pasa de {OVERRIDE_CHARS} caracteres')
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise BadOverrides(f'{OVERRIDES}: «{key}» trae caracteres de control')
        if key in REGEXES:
            try:
                re.compile(value)
            except re.error:
                raise BadOverrides(f'{OVERRIDES}: «{key}» no es una expresión regular válida') from None
    return {**base, **given}, sorted(given)


# Runs in the page, only when the file corrected something: the corrected keys the browser itself refuses (a CSS
# selector it cannot parse, a wording that is not a regular expression in JavaScript). Python cannot check a selector.
VALID = """(a) => {
  const bad = [];
  for (const k of a.css) { try { document.querySelector(a.all[k]); } catch (e) { bad.push(k); } }
  for (const k of a.regex) { try { new RegExp(a.all[k], 'i'); } catch (e) { bad.push(k); } }
  return bad;
}"""

# Runs in the page. Counts, states and directions only: the texts compared (`text`) never come back. Texts are compared
# line by line (spaces inside a line collapsed, blank lines dropped: the editor's own paragraphs add them).
LOOK = """(a) => {
  const shown = e => !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
  const lines = s => (s || '').replace(/\\r/g, '').split('\\n').map(l => l.replace(/[ \\t\\u00a0]+/g, ' ').trim())
    .filter(l => l).join('\\n');
  const name = e => norm(e.getAttribute('aria-label')) || norm(e.innerText);
  const all = (root, sel) => root ? [...root.querySelectorAll(sel)] : [];
  const member = p => {
    const m = /^\\/in\\/([^\\/]+)/.exec(p || '');
    if (!m) return '';
    try { return decodeURIComponent(m[1]).toLowerCase(); } catch (e) { return m[1].toLowerCase(); }
  };
  const top = all(document, a.top).find(s => s.querySelector('h1')) || null;
  const who = top ? norm(top.querySelector('h1').innerText).toLowerCase() : '';
  const landed = member(location.pathname);
  const badges = all(top, a.degree).filter(shown);
  const controls = all(top, 'button, a').filter(shown);
  const message = controls.filter(e => new RegExp(a.message, 'i').test(name(e)));
  const connect = controls.filter(e => new RegExp(a.connect, 'i').test(name(e)));
  const boxes = all(document, a.box).filter(shown);
  const composers = all(document, a.composer).filter(shown);
  const dialogs = all(document, a.dialog).filter(shown);
  const selling = norm(dialogs.map(d => d.innerText).join(' ')).slice(0, 4000);
  const box = boxes.length === 1 ? boxes[0] : null;
  const headers = all(box, a.header).filter(shown);
  const header = headers.length === 1 ? headers[0] : null;
  const links = all(header, 'a[href]').map(l => {
    try { return member(new URL(l.getAttribute('href'), location.href).pathname); } catch (e) { return ''; }
  }).filter(x => x);
  const names = all(header, 'h1, h2, h3, h4, a, span').map(e => norm(e.innerText).toLowerCase()).filter(x => x);
  let owner = 'unknown';
  if (header && links.length) owner = landed && links.every(x => x === landed) ? 'link' : 'other';
  else if (header && names.length) owner = who && names.includes(who) ? 'name' : 'other';
  const inside = all(box, a.composer).filter(shown);
  const composer = inside.length === 1 ? inside[0] : null;
  const sends = all(box, a.send).filter(shown);
  const events = all(box, a.event);
  const kinds = events.map(e => {
    const theirs = e.matches(a.theirs), mine = e.matches(a.mine);
    return theirs && !mine ? 'member' : mine && !theirs ? 'me' : 'unknown';
  });
  const mine = events.filter((e, i) => kinds[i] === 'me');
  const text = a.text == null ? null : lines(a.text);
  const said = e => lines((e.querySelector(a.body) || e).innerText);
  const rows = events.map((e, i) => {
    const t = e.querySelector('time');
    return {from: kinds[i], at: t ? (t.getAttribute('datetime') || norm(t.innerText)).slice(0, 40) : ''};
  });
  const hints = all(box, 'li, time, [role="listitem"]').filter(
    e => !e.closest(a.event) && !e.closest('form') && !e.closest(a.fresh) && !e.closest(a.header));
  const active = document.activeElement;
  return {
    where: location.pathname.split('/').slice(0, 2).join('/'),
    top: top ? 1 : 0,
    badges: badges.length,
    degree: badges.length === 1 ? norm(badges[0].innerText).slice(0, 12) : '',
    buttons: message.length,
    connect: connect.length,
    boxes: boxes.length,
    headers: headers.length,
    owner: owner,
    composers: composers.length,
    in_box: inside.length,
    dialogs: dialogs.length,
    wall: new RegExp(a.inmail, 'i').test(selling) ? 'inmail' : new RegExp(a.premium, 'i').test(selling) ? 'premium' : '',
    lists: all(box, a.list).length,
    loading: all(box, a.loading).filter(shown).length,
    fresh: all(box, a.fresh).filter(shown).length,
    sends: sends.length,
    enabled: sends.length === 1 ? !(sends[0].disabled || sends[0].getAttribute('aria-disabled') === 'true') : null,
    focused: composer ? !!active && (active === composer || composer.contains(active)) : null,
    empty: composer ? lines(composer.innerText) === '' : null,
    typed: composer && text !== null ? lines(composer.innerText) === text : null,
    messages: rows.length,
    from_me: mine.length,
    from_member: kinds.filter(k => k === 'member').length,
    unknown: kinds.filter(k => k === 'unknown').length,
    last: rows.length ? rows[rows.length - 1].from : null,
    last_mine: mine.length && text !== null ? said(mine[mine.length - 1]) === text : null,
    events: rows.slice(-20),
    hints: hints.length,
  };
}"""

# Runs in the page: the thread said it finished loading (nothing spinning, and either messages or the empty thread's own
# sign), and the proof after a send. Both are LOOK's answer, judged where it is read.
LOADED = f'(a) => {{ const s = ({LOOK})(a); return s.boxes === 1 && s.in_box === 1 && !s.loading && (s.messages > 0 || s.fresh > 0); }}'
SENT = (f'(a) => {{ const s = ({LOOK})(a); return (s.owner === "link" || s.owner === "name") && s.unknown === 0 && '
        's.last_mine === true && s.from_me === a.count + 1 && s.empty === true; }')

# Runs in the page: the ONE visible control of a kind, or null (none, or more than one). `which`: message (the top
# card's control), composer, send, or close (the first open bubble's own).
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
# element: depth, tag, role, test ids, classes, type, state; `link: in` on a link to a profile (never its address).
# Capped: 150 elements per area, 3 areas of each kind, 80 characters per label, 40 per text.
# - Accessible names (aria-label): in the profile's top card, of every element (they may carry her name). In the
#   conversation, around a text box and in a dialog, ONLY of buttons, inputs and text boxes: a message, or its sender's
#   line, could sit in any other label.
# - Text: only of buttons and button-like links outside list items, of times, and of a short «1er»-like mark. Never of
#   a paragraph, a heading or a list item (a message is one).
DIGEST = """(a) => {
  const shown = e => !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
  const cut = (s, n) => norm(s).slice(0, n);
  const TAGS = ['BUTTON', 'A', 'FORM', 'TEXTAREA', 'INPUT', 'TIME', 'UL', 'OL', 'LI', 'H1', 'H2', 'H3', 'H4', 'SECTION',
                'HEADER', 'FOOTER', 'ASIDE', 'DIALOG'];
  const IDS = ['data-testid', 'data-test-id', 'data-view-name', 'data-control-name', 'componentkey'];
  const degree = /^\\s*·?\\s*[123]\\s*(er|st|nd|rd|º|\\.º|°)?\\+?\\s*$/;
  const node = (e, root, talk) => {
    let depth = 0;
    for (let p = e; p && p !== root; p = p.parentElement) depth++;
    const out = {d: depth, tag: e.tagName.toLowerCase()};
    const item = !!e.closest('li, [role="listitem"]');
    const field = ['BUTTON', 'INPUT', 'TEXTAREA'].includes(e.tagName) || e.getAttribute('role') === 'textbox';
    const put = (k, v) => { if (v) out[k] = v; };
    put('role', cut(e.getAttribute('role'), 40));
    if (field || (!talk && !item)) put('label', cut(e.getAttribute('aria-label'), 80));
    for (const k of IDS) put(k, cut(e.getAttribute(k), 80));
    put('class', cut(typeof e.className === 'string' ? e.className : '', 160));
    put('type', cut(e.getAttribute('type'), 20));
    if (e.tagName === 'A' && /^\\/in\\//.test((() => { try { return new URL(e.getAttribute('href') || '', location.href).pathname; } catch (x) { return ''; } })())) out.link = 'in';
    if (e.getAttribute('contenteditable')) out.editable = e.getAttribute('contenteditable');
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') out.disabled = true;
    if (!shown(e)) out.hidden = true;
    const buttonish = e.tagName === 'BUTTON' || e.getAttribute('role') === 'button';
    if (e.tagName === 'TIME') { put('text', cut(e.innerText, 40)); put('datetime', cut(e.getAttribute('datetime'), 40)); }
    else if (buttonish && !item) put('text', cut(e.innerText, 40));
    else if (!talk && !e.children.length && degree.test(e.innerText || '')) { out.degree_like = true; put('text', cut(e.innerText, 12)); }
    return out;
  };
  const digest = (root, talk) => {
    const out = [];
    for (const e of [root, ...root.querySelectorAll('*')]) {
      const marked = e.hasAttribute('role') || e.hasAttribute('aria-label') || e.hasAttribute('contenteditable') ||
        IDS.some(k => e.hasAttribute(k)) || (!talk && !e.children.length && degree.test(e.innerText || ''));
      if (e === root || TAGS.includes(e.tagName) || marked) out.push(node(e, root, talk));
      if (out.length >= 150) break;
    }
    return out;
  };
  // Through open shadow roots too: the page may keep the conversation in one, where document.querySelectorAll is blind.
  const all = sel => {
    const found = [], roots = [document];
    for (let i = 0; i < roots.length && i < 50; i++) {
      try { found.push(...roots[i].querySelectorAll(sel)); } catch (x) {}
      try { for (const e of roots[i].querySelectorAll('*')) if (e.shadowRoot) roots.push(e.shadowRoot); } catch (x) {}
    }
    return found;
  };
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
    top: top ? digest(top, false) : [],
    boxes: all(a.box).filter(shown).slice(0, 3).map(r => digest(r, true)),
    headers: all(a.box).filter(shown).slice(0, 3).flatMap(b => [...b.querySelectorAll(a.header)]).slice(0, 3).map(r => digest(r, true)),
    editables: around.slice(0, 3).map(r => digest(r, true)),
    dialogs: all(a.dialog).filter(shown).slice(0, 2).map(r => digest(r, true)),
  };
}"""

# --- The outline: what the page is made of, WITHOUT any ASSUMED selector ------------------------------------------------
# The first probe on the real account (2026-12-28) found no top card with ASSUMED['top'], and since every other reading
# hangs from it, the answer said nothing about the real markup. The outline below hangs from nothing: it walks the whole
# page (open shadow roots and same-origin frames included) and describes what a person would look for. The only keys it
# takes from the selectors are wordings (BROAD and `close`), and a wording that is not a regular expression only shows
# in `errors`.
#
# LIB is the part the four scripts share (OUTLINE, BROAD_LOOK, BROAD_PICK, BROAD_OPENED), so the control the probe
# describes, the one it decides on and the one it clicks are found by the same code.
#
# What may come back, and what never does:
# - Never a message. Inside anything that may hold a conversation (`talk`: an ancestor whose class, id or data
#   attributes say messaging, anything fixed or sticky over the page, anything in a shadow root or a frame, and the
#   whole /messaging pages), an element gives tags, roles, classes, test ids and boxes; an accessible name only when
#   it is a button, an input or a text box; a text only when it is a <button> outside a list item and at most 40
#   characters long. A link's address is cut to its first segment there. A text box never gives its text: only
#   whether it has any.
# - Outside `talk` (her profile's own page): the text of controls (40 characters), of headings (60), accessible names
#   (80), a link's path and the NAMES of its parameters, never their values.
# - `message_like`, `close_like`, `is_name`: whether a wording matched, said even where the text itself is withheld.
LIB = r"""
  const errors = [];
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const cut = (s, n) => norm(s).slice(0, n);
  const rx = k => { try { return new RegExp(a[k], 'i'); } catch (x) { errors.push('regex:' + k); return /(?!)/; } };
  const MESSAGE = rx('broad_message'), LABEL = rx('broad_message_label'), DEGREE = rx('broad_degree'), CLOSE = rx('close');
  const TALK = /(^|[^a-z])msg|messag|mensaj|conversa[ct]i|inbox/i;
  const IDS = ['data-testid', 'data-test-id', 'data-view-name', 'data-control-name', 'componentkey'];
  const PAGE_TALK = /^\/messaging/.test(location.pathname);
  const style = e => { try { return ((e.ownerDocument && e.ownerDocument.defaultView) || window).getComputedStyle(e); } catch (x) { return null; } };
  const shown = e => { try { const s = style(e); return !!e.getClientRects().length && !!s && s.visibility !== 'hidden'; } catch (x) { return false; } };
  // The parent, out of a shadow root to its host and out of a frame to its element.
  const up = e => {
    if (e.parentElement) return e.parentElement;
    const r = e.getRootNode ? e.getRootNode() : null;
    if (r && r.host) return r.host;
    try { return (e.ownerDocument && e.ownerDocument.defaultView && e.ownerDocument.defaultView.frameElement) || null; } catch (x) { return null; }
  };
  // Every element of the page, open shadow roots and same-origin frames included (a closed shadow root cannot be seen).
  const every = [], hosts = [], frames = [];
  const sweep = (root, depth) => {
    let list;
    try { list = root.querySelectorAll('*'); } catch (x) { return; }
    for (const e of list) {
      if (every.length >= 60000) return;
      every.push(e);
      if (e.shadowRoot) { hosts.push(e); if (depth < 4) sweep(e.shadowRoot, depth + 1); }
      if (e.tagName === 'IFRAME' || e.tagName === 'FRAME') {
        frames.push(e);
        let doc = null;
        try { doc = e.contentDocument; } catch (x) {}
        if (doc && depth < 4) sweep(doc, depth + 1);
      }
    }
  };
  sweep(document, 0);
  const inside = e => {
    const r = e.getRootNode ? e.getRootNode() : null;
    return [r && r.host ? 'shadow' : '', e.ownerDocument !== document ? 'frame' : ''].filter(x => x).join('+');
  };
  const ident = e => (typeof e.id === 'string' && e.id && !/^ember\d+$/.test(e.id)) ? e.id.slice(0, 40) : '';
  const seg = e => {
    let s = e.tagName.toLowerCase();
    if (ident(e)) s += '#' + ident(e).slice(0, 30);
    const role = e.getAttribute('role'), view = e.getAttribute('data-view-name'), key = e.getAttribute('componentkey');
    if (role) s += '[role=' + role.slice(0, 20) + ']';
    if (view) s += '[view=' + view.slice(0, 40) + ']';
    if (key) s += '[key=' + key.slice(0, 40) + ']';
    return s;
  };
  // Six ancestors, nearest first, as tag#id[role][view][key]; «(shadow)» or «(frame)» where the chain leaves one.
  const chain = e => {
    const parts = [];
    for (let c = e, p = up(e), i = 0; p && i < 6; c = p, p = up(p), i++)
      parts.push(seg(p) + (c.parentElement ? '' : c.ownerDocument !== p.ownerDocument ? '(frame)' : '(shadow)'));
    return parts.join(' < ').slice(0, 400);
  };
  const fixedSeen = new Map();
  const fixed = e => {  // 'fixed' or 'sticky' when it, or something above it, is laid over the page
    const path = [];
    let found = '';
    for (let p = e; p; p = up(p)) {
      if (fixedSeen.has(p)) { found = fixedSeen.get(p); break; }
      path.push(p);
      const s = style(p), pos = s ? s.position : '';
      if (pos === 'fixed' || pos === 'sticky') { found = pos; break; }
    }
    for (const q of path) fixedSeen.set(q, found);
    return found;
  };
  const own = e => {
    let s = (typeof e.className === 'string' ? e.className : '') + ' ' + (typeof e.id === 'string' ? e.id : '');
    for (const k of IDS) s += ' ' + (e.getAttribute(k) || '');
    return s;
  };
  const talkish = e => TALK.test(own(e));
  const talkSeen = new Map();
  const above = e => {  // something above it says messaging
    const path = [];
    let found = false;
    for (let p = up(e); p; p = up(p)) {
      if (talkSeen.has(p)) { found = talkSeen.get(p); break; }
      path.push(p);
      if (talkish(p)) { found = true; break; }
    }
    for (const q of path) talkSeen.set(q, found);
    return found;
  };
  const talk = e => PAGE_TALK || above(e) || !!fixed(e) || !!inside(e);
  const rect = e => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top + window.scrollY), Math.round(r.width), Math.round(r.height)]; };
  // A person could click it now: it has a size, its middle is in the window and nothing else is on top of it there.
  const hit = e => {
    try {
      if (e.checkVisibility && !e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true, opacityProperty: true, visibilityProperty: true})) return false;
      const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
      if (!(r.width > 1 && r.height > 1) || x < 0 || y < 0 || x > window.innerWidth || y > window.innerHeight) return false;
      const root = e.getRootNode && e.getRootNode().elementFromPoint ? e.getRootNode() : document;
      const h = root.elementFromPoint(x, y);
      return !!h && (h === e || e.contains(h));
    } catch (x) { return false; }
  };
  const address = e => {
    try { return new URL(e.getAttribute('href') || '', location.href); } catch (x) { return null; }
  };
  const member = u => {  // whose profile a link goes to: the identifier after /in/, or ''
    const m = u && u.origin === location.origin ? /^\/in\/([^\/]+)/.exec(u.pathname) : null;
    if (!m) return '';
    try { return decodeURIComponent(m[1]).toLowerCase(); } catch (x) { return m[1].toLowerCase(); }
  };
  const isControl = e => e.tagName === 'BUTTON' || (e.tagName === 'A' && e.hasAttribute('href')) ||
    ['button', 'link'].includes(e.getAttribute('role'));
  const innermost = list => list.filter(e => !list.some(o => o !== e && e.contains(o)));
  const named = e => { const l = norm(e.getAttribute('aria-label')), t = norm(e.innerText); return MESSAGE.test(l) || MESSAGE.test(t) || LABEL.test(l); };
  const closing = e => CLOSE.test(norm(e.getAttribute('aria-label'))) || CLOSE.test(norm(e.innerText));
  // What every described element gives. `t`: it is inside something that may hold a conversation.
  const base = (e, t) => {
    const o = {tag: e.tagName.toLowerCase()};
    const put = (k, v) => { if (v) o[k] = v; };
    const role = e.getAttribute('role') || '';
    const field = ['BUTTON', 'INPUT', 'TEXTAREA'].includes(e.tagName) || role === 'textbox' || e.hasAttribute('contenteditable');
    put('role', cut(role, 30));
    if (field || !t) put('label', cut(e.getAttribute('aria-label'), 80));
    for (const k of IDS) put(k, cut(e.getAttribute(k), 80));
    put('id', ident(e));
    put('class', cut(typeof e.className === 'string' ? e.className : '', 80));
    put('type', cut(e.getAttribute('type'), 20));
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') o.disabled = true;
    if (!shown(e)) o.hidden = true;
    put('fixed', fixed(e));
    put('in', inside(e));
    if (t) o.talk = true;
    o.box = rect(e);
    o.chain = chain(e);
    return o;
  };
  // A button or a link. `open`: its wording already matched the message control's own, so its name is not withheld.
  const control = (e, open) => {
    const t = !open && talk(e), o = base(e, t);
    const label = norm(e.getAttribute('aria-label')), text = norm(e.innerText);
    const item = !!e.closest('li, [role="listitem"], [role="option"], [role="row"]');
    if (open) { if (label) o.label = label.slice(0, 80); if (text) o.text = text.slice(0, 40); }
    else if (!t) { if (text) o.text = text.slice(0, 40); }
    else if (e.tagName === 'BUTTON' && !item && text && text.length <= 40) o.text = text;
    if (e.hasAttribute('href')) {
      const u = address(e);
      if (u) {
        const here = u.origin === location.origin;
        o.href = t ? '/' + (u.pathname.split('/')[1] || '').slice(0, 30) : ((here ? '' : u.host.slice(0, 40)) + u.pathname).slice(0, 80);
        if (!here) o.outside = true;
        if (!t) { const names = [...new Set([...u.searchParams.keys()])].slice(0, 8).map(k => k.slice(0, 24)); if (names.length) o.params = names; }
      }
    }
    if (MESSAGE.test(label) || MESSAGE.test(text) || LABEL.test(label)) o.message_like = true;
    if (CLOSE.test(label) || CLOSE.test(text)) o.close_like = true;
    o.hit = hit(e);
    return o;
  };
  // Elements one of whose own pieces of text is, whole, a degree mark («· 1st», «2º»).
  const marks = () => {
    const found = [];
    for (const e of every) {
      for (const n of e.childNodes) {
        if (n.nodeType !== 3 || !n.nodeValue || n.nodeValue.length > 60) continue;
        const text = norm(n.nodeValue), m = text ? DEGREE.exec(text) : null;
        if (!m || !shown(e)) continue;
        found.push({e, text: text.slice(0, 20), digit: m[1] || m[2] || (/[123]/.exec(m[0]) || [''])[0]});
        break;
      }
    }
    return found;
  };
  const closers = () => innermost(every.filter(e => e.tagName === 'BUTTON' && shown(e) && closing(e) && hit(e)));
  // What tells that something opened: text boxes and dialogs on screen, and controls that close a conversation.
  const opened = () => ({
    fields: every.filter(e => ((e.hasAttribute('contenteditable') && e.getAttribute('contenteditable') !== 'false') || e.tagName === 'TEXTAREA' || e.getAttribute('role') === 'textbox') && shown(e)).length,
    dialogs: every.filter(e => (e.getAttribute('role') === 'dialog' || (e.tagName === 'DIALOG' && e.hasAttribute('open'))) && shown(e)).length,
    closers: closers().length,
  });
  // Her name as the page itself gives it: the tab's title without LinkedIn's own words, and the first heading.
  const whose = () => {
    const found = [];
    const title = norm(document.title).replace(/^\(\d+\+?\)\s*/, '').replace(/\s*[|\-–—]\s*LinkedIn.*$/i, '').trim();
    if (title.length >= 2 && !/^linkedin$/i.test(title)) found.push({from: 'title', name: title.toLowerCase()});
    const h1 = every.find(e => e.tagName === 'H1' && shown(e) && norm(e.innerText).length >= 2);
    if (h1) found.push({from: 'h1', name: norm(h1.innerText).toLowerCase()});
    return found;
  };
  // Where that name is written in the first 900 px: an element one of whose own pieces of text is exactly the name,
  // or a heading that reads exactly so.
  const holds = (e, name) => { for (const n of e.childNodes) if (n.nodeType === 3 && norm(n.nodeValue).toLowerCase() === name) return true; return false; };
  const written = name => every.filter(e => (holds(e, name) || ((e.tagName === 'H1' || e.tagName === 'H2') && norm(e.innerText).toLowerCase() === name)) &&
    shown(e) && !inside(e).includes('frame') && rect(e)[1] < 900);
  // The probe's second look: the ONE control that writes to the person of this profile, by wording alone, and only
  // when the page leaves no doubt. Every count is in the report, so a «no» explains itself.
  // - the page is a profile (/in/<id>/) and says whose (`whose`), and that name is written on the page (`names`);
  // - candidates: visible buttons and links in the first 900 px that a person could click now, outside frames, whose
  //   name is the message wording; one whose name starts like «Message …» and names somebody else is left out;
  // - scope: the nearest thing above her name (12 levels at most) that holds a candidate. It must hold exactly one,
  //   no link to anybody else's profile, and from one to four degree marks that all say 1.
  const broad = () => {
    const report = {decision: '', profile: false, name_from: '', names: 0, candidates: 0, other_person: 0, in_scope: 0,
                    levels: 0, others: 0, marks: 0, near: [], found: [], open: opened()};
    const landed = (/^\/in\/([^\/]+)\/?$/.exec(location.pathname) || [])[1] || '';
    report.profile = !!landed;
    let who = {from: '', name: ''}, names = [];
    for (const w of whose()) { const n = written(w.name); if (n.length) { who = w; names = n; break; } }
    report.name_from = who.from;
    report.names = names.length;
    const all = marks();
    report.marks = all.length;
    let cands = innermost(every.filter(e => isControl(e) && shown(e) && named(e) && !inside(e).includes('frame') && rect(e)[1] < 900 && hit(e)));
    const other = cands.filter(e => { const l = norm(e.getAttribute('aria-label')).toLowerCase(); return LABEL.test(l) && who.name && !l.includes(who.name); });
    report.other_person = other.length;
    cands = cands.filter(e => !other.includes(e));
    report.candidates = cands.length;
    const done = why => { report.decision = why; return {report, pick: null}; };
    if (!landed || PAGE_TALK) return done('not_profile');
    if (!who.name) return done('no_name');
    if (!cands.length) return done('none');
    let scope = null, levels = 0, apart = false;
    for (const n of names) {
      let p = n;
      for (let i = 1; i <= 12 && (p = up(p)); i++) {
        if (cands.some(c => p.contains(c))) {
          if (!scope || scope.contains(p)) { scope = p; levels = i; }
          else if (!p.contains(scope)) apart = true;  // her name is written in two places that each hold a candidate
          break;
        }
      }
    }
    if (!scope) return done('none_near_name');
    if (apart) return done('ambiguous_name');
    report.levels = levels;
    const mine = cands.filter(c => scope.contains(c));
    report.in_scope = mine.length;
    report.found = mine.slice(0, 3).map(e => control(e, true));
    let own_id = landed;
    try { own_id = decodeURIComponent(landed); } catch (x) {}
    own_id = own_id.toLowerCase();
    report.others = [...scope.querySelectorAll('a[href]')].filter(l => { const m = member(address(l)); return m && m !== own_id; }).length;
    const near = all.filter(m => scope.contains(m.e));
    report.near = near.slice(0, 6).map(m => ({tag: m.e.tagName.toLowerCase(), text: m.text, digit: m.digit, chain: chain(m.e)}));
    if (mine.length !== 1) return done('ambiguous');
    if (report.others) return done('other_profiles_in_scope');
    if (!near.length) return done('no_degree');
    if (near.length > 4) return done('degree_unclear');
    if (near.some(m => m.digit !== '1')) return done('not_first');
    report.decision = 'click';
    return {report, pick: mine[0]};
  };
"""

# Runs in the page, for the probe only. Capped at about 250 elements (20 headings, 150 controls, 10 degree marks, 30
# text boxes and forms, 40 kinds of messaging-looking elements) and 80 characters per string (a chain of ancestors: 400).
OUTLINE = '(a) => {' + LIB + r"""
  const out = {};
  const safe = (k, f, empty) => { try { out[k] = f(); } catch (x) { out[k] = empty; errors.push(k + ':' + String((x && x.name) || 'error')); } };
  const count = f => every.filter(f).length;
  safe('page', () => ({
    path: location.pathname.slice(0, 120), title: cut(document.title, 40), title_len: (document.title || '').length,
    view: [window.innerWidth, window.innerHeight], scroll: Math.round(window.scrollY), elements: every.length,
    main: count(e => e.tagName === 'MAIN' || e.getAttribute('role') === 'main'), h1: count(e => e.tagName === 'H1'),
    h2: count(e => e.tagName === 'H2'), dialogs: count(e => e.getAttribute('role') === 'dialog' || e.tagName === 'DIALOG'),
    iframes: frames.length, shadow_hosts: hosts.length, lists: count(e => e.tagName === 'UL' || e.tagName === 'OL' || e.getAttribute('role') === 'list'),
    items: count(e => e.tagName === 'LI' || e.getAttribute('role') === 'listitem'), times: count(e => e.tagName === 'TIME'),
    times_dated: count(e => e.tagName === 'TIME' && e.hasAttribute('datetime')), open: opened(),
  }), {});
  safe('hosts', () => hosts.slice(0, 6).map(e => ({node: seg(e), class: cut(typeof e.className === 'string' ? e.className : '', 80),
    elements: (() => { try { return e.shadowRoot.querySelectorAll('*').length; } catch (x) { return null; } })(), fixed: fixed(e), box: rect(e), chain: chain(e)})), []);
  safe('frames', () => frames.slice(0, 6).map(e => {
    const u = (() => { try { return new URL(e.getAttribute('src') || '', location.href); } catch (x) { return null; } })();
    let readable = false;
    try { readable = !!e.contentDocument; } catch (x) {}
    return {node: seg(e), src: u ? ((u.origin === location.origin ? '' : u.host.slice(0, 40)) + u.pathname).slice(0, 80) : '',
            readable, hidden: !shown(e), box: rect(e), chain: chain(e)};
  }), []);
  safe('headings', () => {
    const who = whose().map(w => w.name);
    return every.filter(e => e.tagName === 'H1' || e.tagName === 'H2').slice(0, 20).map(e => {
      const t = talk(e), text = norm(e.innerText || e.textContent), o = {tag: e.tagName.toLowerCase()};
      if (!t) o.text = text.slice(0, 60); else { o.talk = true; o.len = text.length; }
      if (who.includes(text.toLowerCase())) o.is_name = true;
      if (!shown(e)) o.hidden = true;
      if (fixed(e)) o.fixed = fixed(e);
      if (inside(e)) o.in = inside(e);
      o.box = rect(e); o.chain = chain(e);
      return o;
    });
  }, []);
  safe('controls', () => {
    const seen = every.filter(e => isControl(e) && shown(e)).map(e => ({e, r: rect(e), f: fixed(e)})).filter(c => c.r[1] < 1500 || c.f);
    out.controls_total = seen.length;
    const rank = c => (named(c.e) || closing(c.e)) ? 0 : c.f ? 2 : 1;
    seen.forEach(c => { c.k = rank(c); });
    seen.sort((x, y) => x.k - y.k || x.r[1] - y.r[1] || x.r[0] - y.r[0]);
    return seen.slice(0, 150).map(c => control(c.e, false));
  }, []);
  safe('degrees', () => {
    const all = marks();
    out.degrees_total = all.length;
    return all.slice(0, 10).map(m => { const o = {tag: m.e.tagName.toLowerCase(), text: m.text, digit: m.digit, box: rect(m.e), chain: chain(m.e)};
      if (fixed(m.e)) o.fixed = fixed(m.e); if (inside(m.e)) o.in = inside(m.e); return o; });
  }, []);
  safe('fields', () => {
    const all = every.filter(e => e.hasAttribute('contenteditable') || e.tagName === 'TEXTAREA' || e.getAttribute('role') === 'textbox' || e.tagName === 'FORM');
    out.fields_total = all.length;
    return all.slice(0, 30).map(e => {
      const o = base(e, true);
      if (e.hasAttribute('contenteditable')) o.editable = cut(e.getAttribute('contenteditable'), 20) || 'true';
      const hint = cut(e.getAttribute('aria-placeholder') || e.getAttribute('placeholder') || e.getAttribute('data-placeholder'), 80);
      if (hint) o.placeholder = hint;
      if (e.tagName === 'FORM') o.buttons = e.querySelectorAll('button').length;
      else o.has_text = norm(e.tagName === 'TEXTAREA' ? e.value : e.textContent).length > 0;
      return o;
    });
  }, []);
  safe('messaging', () => {
    const kinds = new Map();
    let total = 0;
    for (const e of every) {
      if (!talkish(e)) continue;
      total++;
      const cls = cut(typeof e.className === 'string' ? e.className : '', 80);
      const sig = [e.tagName, cls, e.getAttribute('role') || '', ident(e), ...IDS.map(k => e.getAttribute(k) || '')].join('|');
      const had = kinds.get(sig);
      if (had) { had.n++; continue; }
      if (kinds.size >= 40) continue;
      const o = {tag: e.tagName.toLowerCase(), n: 1};
      const put = (k, v) => { if (v) o[k] = v; };
      put('role', cut(e.getAttribute('role'), 30));
      for (const k of IDS) put(k, cut(e.getAttribute(k), 80));
      put('id', ident(e));
      put('class', cls);
      if (!shown(e)) o.hidden = true;
      put('fixed', fixed(e));
      put('in', inside(e));
      o.box = rect(e); o.chain = chain(e);
      kinds.set(sig, o);
    }
    out.messaging_total = total;
    return [...kinds.values()];
  }, []);
  out.errors = errors.slice(0, 20);
  return out;
}"""

# Runs in the page, for the probe only: the second look's report (LIB's `broad`), the control it decided on, and
# whether something answered the click. `which`: message, or close (the ONE visible control that closes a conversation).
BROAD_LOOK = '(a) => {' + LIB + r"""
  const report = broad().report;
  report.errors = errors.slice(0, 20);
  return report;
}"""
BROAD_PICK = '([a, which]) => {' + LIB + r"""
  if (which === 'close') { const c = closers(); return c.length === 1 ? c[0] : null; }
  const b = broad();
  return b.report.decision === 'click' ? b.pick : null;
}"""
BROAD_OPENED = '([a, before]) => {' + LIB + r"""
  const o = opened();
  return !/^\/in\//.test(location.pathname) || o.fields !== before.fields || o.dialogs !== before.dialogs || o.closers !== before.closers;
}"""
BROAD_NEEDS = 45.0  # seconds the second look may still need (click, wait, describe, come back): not started with less left


# What `probe` answers with when the screen could not be read at all (LOOK itself failed): nothing was seen.
BLANK = {'where': '', 'top': 0, 'badges': 0, 'degree': '', 'buttons': 0, 'connect': 0, 'boxes': 0, 'headers': 0,
         'owner': 'unknown', 'composers': 0, 'in_box': 0, 'dialogs': 0, 'wall': '', 'lists': 0, 'loading': 0, 'fresh': 0,
         'sends': 0, 'enabled': None, 'focused': None, 'empty': None, 'typed': None, 'messages': 0, 'from_me': 0,
         'from_member': 0, 'unknown': 0, 'last': None, 'last_mine': None, 'events': [], 'hints': 0}


class Changed(Exception):
    """The screen is not the one this code knows (a control missing or repeated, something unexpected on it): a failure
    of ours to recognize it, never LinkedIn pushing back. The message says what was counted."""


class Refusal(Exception):
    """The screen was read and the message must not be sent: `code` says which rule (servicio.MESSAGE_KINDS)."""

    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code


class Late(Exception):
    """Not enough of the operation's time is left to type the text and see the proof: nothing was typed."""


def member_key(path):
    """What the store keeps of who a message went to: a hash of the profile path's identifier, never the identifier."""
    ident = unquote(path.strip('/').split('/')[-1]).casefold()
    return hashlib.sha256(ident.encode()).hexdigest()[:32]


def text_key(text):
    """What the store keeps of a text sent to a member: a hash of it without case or spacing, never the text."""
    return hashlib.sha256(' '.join(text.casefold().split()).encode()).hexdigest()[:32]


def degree(text):
    found = re.match(r'\s*·?\s*([123])', text or '')
    return int(found.group(1)) if found else None


def thread(state):
    return {'exists': bool(state['messages']), 'messages': state['messages'], 'from_me': state['from_me'],
            'from_member': state['from_member'], 'unknown': state['unknown'], 'last': state['last'],
            'events': state['events']}


def key_ms(length):
    """Milliseconds per key before jitter: quicker for a long text so it fits TYPING_MS, within KEY_MS."""
    return min(max(TYPING_MS / max(length, 1), KEY_MS[0]), KEY_MS[1])


def typing_seconds(length):
    """The longest typing a text of that length can take: every key at its slowest, plus the driver's own time."""
    return length * (key_ms(length) * JITTER[1] + KEY_OVERHEAD_MS) / 1000


class Conversation:
    def __init__(self, page, path, rand=random.uniform, budget=BUDGET, clock=time.monotonic, selectors=None,
                 overrides=()):
        self.page, self.tab, self.path, self.rand = page, page.tab, path, rand
        self.budget, self.clock, self.started = budget, clock, clock()
        # What the steps look for: ASSUMED and BROAD, with the data folder's corrections on top (selectors()).
        self.sel, self.overrides = dict(selectors or {**ASSUMED, **BROAD}), sorted(overrides)
        self.invalid = False  # a corrected selector the browser itself refused: nothing is looked for with it
        self.state = None  # the last look at the screen
        self.landed = ''  # where her profile's address ended: /in/<public id>/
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
        self.landed = f'/{landed}/'

    def keys(self):
        """The store's keys of this member: by the identifier asked and by the address her profile landed on (the same
        person asked for by her profile id and by her public id is one person)."""
        return sorted({member_key(self.path), *([member_key(self.landed)] if self.landed else [])})

    async def look(self, text=None):
        self.state = await self.tab.evaluate(LOOK, {**self.sel, 'text': text})
        return self.state

    async def pick(self, which, n=0):
        return (await self.tab.evaluate_handle(PICK, [self.sel, which, n])).as_element()

    # --- opening ---------------------------------------------------------------------------------------------------------
    async def open(self, lenient=False, force=False):
        """Her profile, then her message box, loaded and checked. Raises Changed, Refusal or pagina.Stop; self.state is
        the last look either way. `lenient` (the probe): a failed check does not end the visit while the box can still
        be opened, so one probe shows the whole screen; the first failure is raised at the end. Even so, «Enviar
        mensaje» is only clicked on someone read as 1st degree (elsewhere it may open an InMail composer), unless
        `force`."""
        problem = None

        def fail(exc):
            nonlocal problem
            if not lenient:
                raise exc
            problem = problem or exc

        await self.tab.goto(pagina.ORIGIN + self.path, wait_until='domcontentloaded', timeout=30000)
        await self.guard()
        if self.overrides:
            # Fail closed, probe and send alike: a corrected key the browser cannot use is never looked for with.
            keys = {'all': self.sel, 'css': [k for k in self.overrides if k not in REGEXES],
                    'regex': [k for k in self.overrides if k in REGEXES]}
            self.invalid = True
            bad = await self.tab.evaluate(VALID, keys)
            if bad:
                raise Changed(f'{OVERRIDES}: el navegador no acepta {", ".join(sorted(bad))}; no se buscó nada con esos '
                              'selectores.')
            self.invalid = False
        try:
            await self.tab.locator(f'{self.sel["top"]} h1').first.wait_for(state='visible', timeout=SLOW)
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
        if first != 1 and not force:
            raise problem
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
            await self.tab.wait_for_function(OPENED, arg=self.sel, timeout=TIMEOUT + 3000 if lenient else SLOW)
        except Exception:
            if not lenient:
                raise
            problem = problem or Changed('Nada se abrió tras pulsar «Enviar mensaje».')
        await self.guard(moved=True)
        state = await self.look()
        if state['wall'] or state['where'] != '/in' or state['boxes'] != 1:
            if problem:
                raise problem
            return self.check(state)  # raises: a wall, another page, or not one bubble
        try:
            state = await self.settle(TIMEOUT if lenient else SLOW)
        except Changed as exc:
            fail(exc)
            state = self.state
        if problem:
            raise problem
        return self.check(state)

    async def settle(self, timeout):
        """Wait until the thread says it finished loading, then until two looks agree. A thread still loading reads as
        an empty one, so without the positive sign nothing is believed."""
        try:
            await self.tab.wait_for_function(LOADED, arg={**self.sel, 'text': None}, timeout=timeout)
        except Exception:
            state = await self.look()
            raise Changed(f'La conversación no dio señal de haber terminado de cargar ({state["loading"]} cargando, '
                          f'{state["messages"]} mensajes, {state["fresh"]} señales de hilo vacío).') from None
        before = await self.look()
        await self.tab.wait_for_timeout(int(self.rand(600, 1400)))
        state = await self.look()
        same = ('messages', 'from_me', 'from_member', 'unknown', 'hints', 'fresh', 'loading', 'owner')
        if any(before[k] != state[k] for k in same):
            raise Changed('La conversación seguía cambiando mientras se leía.')
        return state

    def check(self, state):
        """The box as a send needs it: no wall, one bubble that names her, one composer, one list whose every message
        has a known direction, one send control."""
        if state['wall']:
            raise Refusal('message_wall', f'LinkedIn muestra un muro de {"InMail" if state["wall"] == "inmail" else "Premium"} '
                                          'en vez del cuadro de mensaje; no se envió nada.')
        if state['where'] != '/in':
            raise Changed(f'El control llevó a otra página ({state["where"]}) en vez de abrir la conversación sobre el perfil.')
        if state['boxes'] != 1:
            raise Changed(f'No hay exactamente una conversación abierta ({state["boxes"]}; {state["dialogs"]} diálogos).')
        if state['headers'] != 1 or state['owner'] not in OWNERS:
            # Fail closed: a bubble that does not say it is hers is not typed into, whoever it belongs to.
            raise Changed(f'La conversación abierta no se reconoce como la de esta persona ({state["headers"]} cabeceras, '
                          f'dueño «{state["owner"]}»).')
        if state['in_box'] != 1 or state['composers'] != 1:
            raise Changed(f'No hay exactamente un cuadro de texto ({state["in_box"]} en la conversación, '
                          f'{state["composers"]} en la página).')
        if state['lists'] != 1:
            raise Changed(f'No se reconoce la lista de mensajes de la conversación ({state["lists"]}).')
        if state['unknown']:
            raise Changed(f'Hay {state["unknown"]} mensajes cuya dirección no se reconoce (ni de la cuenta ni de ella).')
        if state['loading']:
            raise Changed('La conversación volvió a cargar mientras se leía.')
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
        if expect == 'empty':
            # Fail closed: a thread this code cannot read must never pass for an empty one.
            if state['hints']:
                raise Changed('La conversación parece tener contenido que no se reconoce como mensajes '
                              f'({state["hints"]} señales).')
            if state['fresh'] != 1:
                raise Changed(f'No está la señal de una conversación sin mensajes ({state["fresh"]}).')

    # --- the probe ---------------------------------------------------------------------------------------------------------
    async def probe(self, sending, force=False):
        """What is on screen, for whoever corrects the selectors. Never raises for a screen it does not know: that is
        the answer (`refusal`, `reason`). Only LinkedIn pushing back raises (pagina.Stop). Types nothing; clicks only
        what opens and closes the box, and what opens it only when she reads as 1st degree or `force` says so.

        Besides what ASSUMED reads, the answer always carries `outline` (OUTLINE: what the page is made of, found
        without any ASSUMED selector) and, when ASSUMED did not find her message control on her own profile, `broad`:
        the second look (see `broad`)."""
        code = reason = ''
        try:
            await self.open(lenient=True, force=force)
        except Refusal as exc:
            code, reason = exc.code, str(exc)
        except Changed as exc:
            code, reason = 'message_screen', str(exc)
        except pagina.Stop:
            raise
        except Exception as exc:
            # Never the page's own words (a driver's error may quote the markup): what kind of failure, no more.
            code, reason = 'message_screen', f'El sondeo no pudo terminar de leer la pantalla ({type(exc).__name__}).'
        await self.guard(moved=True)  # LinkedIn pushing back is not something to describe: the account stops
        read = True
        try:
            state = await self.look() if self.clicked or self.state is None else self.state
        except Exception:
            state, read = dict(BLANK), False
        outline = await self.describe(OUTLINE)
        digest = await self.describe(DIGEST) or {'top': [], 'boxes': [], 'headers': [], 'editables': [], 'dialogs': []}
        second = None
        if code == 'message_screen' and not self.clicked and self.landed and not self.invalid:
            second = await self.broad()
        try:
            closed = await self.close()
        except Exception:
            closed = False
        if self.clicked and not state['boxes'] and state['where'] == '/in' and not self.invalid:
            # ASSUMED's control was clicked and what it opened is not a box ASSUMED knows: close it by wording.
            closed = await self.shut(0) is not False and closed
        if second and second.get('clicked'):
            closed = closed and (second.get('returned') if second.get('moved') else second.get('closed')) is True
        return {'degree': degree(state['degree']), 'button': state['buttons'], 'clicked': self.clicked,
                'opened': state['boxes'] == 1, 'owner': state['owner'],
                'wall': state['wall'] or ('connect' if not state['buttons'] and state['connect'] else ''),
                'thread': thread(state), 'composer': {'count': state['in_box'], 'empty': state['empty']},
                'send': {'count': state['sends'], 'enabled': state['enabled']},
                'counts': {k: state[k] for k in ('top', 'badges', 'connect', 'boxes', 'headers', 'composers', 'dialogs',
                                                 'lists', 'loading', 'fresh', 'hints')},
                'where': state['where'], 'refusal': code, 'reason': reason, 'sending': bool(sending), 'closed': closed,
                'read': read, 'overrides': list(self.overrides), 'digest': digest, 'outline': outline, 'broad': second}

    async def describe(self, script):
        """One of the probe's describing scripts (OUTLINE, DIGEST, BROAD_LOOK), or None when it could not run: a
        description that fails never takes the rest of the answer with it."""
        try:
            return await self.tab.evaluate(script, self.sel)
        except Exception:
            return None

    def tabs(self):
        try:
            return list(self.page.ctx.pages)
        except Exception:
            return []

    def on_profile(self):
        try:
            return bool(self.landed) and unquote(urlsplit(self.tab.url).path).casefold().strip('/') == self.landed.strip('/')
        except Exception:
            return False

    async def broad(self):
        """The probe's second look, for when ASSUMED did not find her message control. NEVER part of a send: `ready`
        does not call it, and a send that does not recognize the screen refuses.

        BROAD_LOOK decides in the page, by wording alone, whether there is exactly ONE control that writes to the
        person of this profile and she reads as 1st degree (LIB's `broad`: every count is in the answer). Anything else
        (none, two, another person's, no degree mark, a mark that is not 1) clicks nothing and says which. On «click»:
        that one control is clicked once, the page gets a moment, and it is described again (`outline`, `digest`),
        wherever it went: an overlay on the profile, a dialog, or a whole page such as /messaging/… (`moved`), which
        is described like any other and then left for her profile again. Nothing is typed. A conversation it opened is
        closed only by the ONE control worded as closing a conversation that was not there before.

        Returns the report. Raises only pagina.Stop (LinkedIn pushed back)."""
        out = {'decision': '', 'clicked': None, 'moved': '', 'opened': None, 'closed': None, 'returned': None, 'tabs': [],
               'failed': ''}
        stage = 'look'
        try:
            seen = await self.tab.evaluate(BROAD_LOOK, self.sel)
            out.update({k: seen.get(k) for k in ('decision', 'profile', 'name_from', 'names', 'candidates', 'other_person',
                                                 'in_scope', 'levels', 'others', 'marks', 'near', 'found', 'open',
                                                 'errors')})
            if seen.get('decision') != 'click':
                return out
            if self.clock() - self.started > self.budget - BROAD_NEEDS:
                out['decision'] = 'late'  # not enough of the operation's time left to click, describe and come back
                return out
            stage = 'pick'
            button = (await self.tab.evaluate_handle(BROAD_PICK, [self.sel, 'message'])).as_element()
            if button is None:
                out['decision'] = 'changed'  # the page changed between the look and the click: nothing was clicked
                return out
            before = self.tabs()
            stage = 'click'
            out['clicked'] = (seen.get('found') or [None])[0]
            await button.click(timeout=TIMEOUT)
            stage = 'wait'
            try:
                await self.tab.wait_for_function(BROAD_OPENED, arg=[self.sel, seen.get('open') or {}],
                                                 timeout=TIMEOUT + 3000, polling=500)
            except Exception:
                pass  # a whole-page navigation ends the wait too; what happened is read below
            await self.tab.wait_for_timeout(2000)
            try:
                await self.tab.wait_for_load_state('domcontentloaded', timeout=TIMEOUT)
            except Exception:
                pass
            await self.guard(moved=True)
            stage = 'describe'
            path = urlsplit(self.tab.url).path
            out['moved'] = '' if path.startswith('/in/') else path[:120]
            out['outline'] = await self.describe(OUTLINE)
            out['digest'] = await self.describe(DIGEST)
            after = await self.describe(BROAD_LOOK) or {}
            out['after'] = after.get('open')
            out['opened'] = bool(out['moved']) or (after.get('open') is not None and after.get('open') != seen.get('open'))
            stage = 'tabs'
            for extra in [tab for tab in self.tabs() if tab is not self.tab and tab not in before]:
                out['tabs'].append(urlsplit(extra.url).path[:120])  # the click opened another tab: said, and closed
                await extra.close()
            stage = 'leave'
            if out['moved']:
                out['returned'] = await self.back()
                await self.guard(moved=True)
            else:
                out['closed'] = await self.shut((seen.get('open') or {}).get('closers'))
                if out['closed'] is None:  # nothing to close by wording: closed only if nothing opened
                    out['closed'] = not out['opened']
        except pagina.Stop:
            raise
        except Exception as exc:
            out['failed'] = f'{stage}: {type(exc).__name__}'
        return out

    async def shut(self, before):
        """Close the conversation the probe's own click opened, by wording alone: the ONE visible control worded as
        closing a conversation (`close`), and only when there were `before` (0) of them before the click. True: it was
        clicked and none is left. False: clicked and still there. None: no such single control, nothing clicked."""
        try:
            if before != 0:
                return None
            button = (await self.tab.evaluate_handle(BROAD_PICK, [self.sel, 'close'])).as_element()
            if button is None:
                return None
            await button.click(timeout=TIMEOUT)
            await self.tab.wait_for_timeout(600)
            left = await self.describe(BROAD_LOOK) or {}
            return (left.get('open') or {}).get('closers') == 0
        except Exception:
            return False

    async def back(self):
        """From the page the second look's click led to, to her profile again: back as a person would, and when that
        does not land on it, her profile's address, if the operation's time allows. Whether it is on her profile."""
        try:
            await self.tab.go_back(wait_until='domcontentloaded', timeout=10000)
        except Exception:
            pass
        if self.on_profile():
            return True
        if self.clock() - self.started > self.budget - 20:
            return False
        try:
            await self.tab.goto(pagina.ORIGIN + self.path, wait_until='domcontentloaded', timeout=15000)
        except Exception:
            return False
        return self.on_profile()

    # --- the send ----------------------------------------------------------------------------------------------------------
    async def ready(self, text, expect, count, known=None):
        """Open, check, type. Returns the send control, not clicked: nothing has left yet. `known(keys)` is the caller's
        own check of her keys once the address her profile landed on is known (it raises to refuse)."""
        state = await self.open()
        if known:
            known(self.keys())
        self.expected(state, expect, count)
        if state['empty'] is not True:
            raise Refusal('message_draft', 'El cuadro de texto ya tenía algo escrito; no se envió nada.')
        # The typing at its slowest, the proof's wait and a margin must fit what is left: a text cut by the deadline
        # would stay in her box as a draft.
        need = typing_seconds(len(text)) + SLOW / 1000 + 5
        if self.clock() - self.started + need > self.budget:
            raise Late(f'No queda tiempo para escribir el texto y comprobar el envío (hacen falta {need:.0f} s).')
        composer = await self.pick('composer')
        if composer is None:
            raise Changed('El cuadro de texto cambió mientras se leía.')
        await composer.click(timeout=TIMEOUT)
        state = self.check(await self.look())
        if state['focused'] is not True or state['empty'] is not True:
            raise Changed('El cursor no quedó dentro del cuadro de texto de esta conversación.')
        self.typed = True
        pace = key_ms(len(text))
        for i, line in enumerate(text.split('\n')):
            if i:
                await self.tab.keyboard.press('Shift+Enter')  # a bare Enter may send (the account's own setting)
                await self.tab.wait_for_timeout(int(self.rand(200, 500)))
            # Word by word: a deadline that cuts the typing leaves at most one word still on its way to the page.
            for word in re.findall(r'\S+\s*|\s+', line):
                await self.tab.keyboard.type(word, delay=int(pace * self.rand(*JITTER)))
        await self.tab.wait_for_timeout(int(self.rand(500, 1200)))
        await self.guard(moved=True)
        state = self.check(await self.look(text))
        self.expected(state, expect, count)  # as the caller expected, again: she may have written meanwhile
        if state['focused'] is not True:
            raise Changed('El cursor salió del cuadro de texto mientras se escribía.')
        if state['typed'] is not True:
            raise Changed('El texto escrito en el cuadro no coincide con el pedido.')
        if state['enabled'] is not True:
            raise Changed('El control de enviar no se activó con el texto escrito.')
        button = await self.pick('send')
        if button is None:
            raise Changed('El control de enviar cambió mientras se leía.')
        return button

    async def send(self, button, text, count):
        """ONE click, then the proof: in her bubble, the text is the thread's last outgoing message, one more than
        before, and the composer is empty again. Anything else raises, and the caller reports an uncertain write."""
        await button.click(timeout=TIMEOUT)
        await self.tab.wait_for_function(SENT, arg={**self.sel, 'text': text, 'count': count}, timeout=SLOW)
        await self.guard(moved=True)
        state = await self.look(text)
        if state['owner'] not in OWNERS or state['last_mine'] is not True or state['from_me'] != count + 1:
            raise Changed('El mensaje no quedó como el último de la cuenta en la conversación.')
        self.typed = False
        return {'sent': True, 'ordinal': count + 1, 'thread': thread(state), 'closed': await self.close()}

    # --- leaving the page as a person would ----------------------------------------------------------------------------
    async def close(self):
        """Close every open bubble by its own close control. True when none is left. Never raises. It never touches a
        composer: after a click on send whose fate is unknown, this is all that may be done."""
        try:
            for _ in range(3):
                button = await self.pick('close')
                if button is None:
                    break
                await button.click(timeout=TIMEOUT)
                await self.tab.wait_for_timeout(400)
            return not (await self.tab.evaluate(LOOK, {**self.sel, 'text': None}))['boxes']
        except Exception:
            return False

    async def tidy(self):
        """After a failure BEFORE the click on send: take back what was typed (LinkedIn keeps a draft per thread, and a
        later message would be typed after it) and close the box. Only in the one bubble that names her, and only with
        the focus inside its composer (Control+A anywhere else selects the page). Waits first for a word still on its
        way. Never raises; a draft left behind refuses the next send by itself (`message_draft`)."""
        try:
            if self.typed:
                await self.tab.wait_for_timeout(1500)
                for _ in range(2):
                    state = await self.look()
                    if state['boxes'] != 1 or state['owner'] not in OWNERS or state['in_box'] != 1:
                        break
                    if state['empty'] is True:
                        self.typed = False
                        break
                    composer = await self.pick('composer')
                    if composer is None:
                        break
                    await composer.click(timeout=TIMEOUT)
                    if (await self.look())['focused'] is not True:
                        break
                    await self.tab.keyboard.press('Control+A')
                    await self.tab.keyboard.press('Backspace')
                    await self.tab.wait_for_timeout(400)
        except Exception:
            pass
        if self.clicked:
            return await self.close()
        return True
