"""Fixed DOM steps on ONE member's message box: a first private message to a 1st-degree connection (owner's decision of
2026-12-18; until then nothing here existed and no message could leave, INB-08). No caller-supplied selectors, URLs or
scripts: the caller gives a profile path, and for a send the text and the thread state it expects.

How the box is opened, and why this way: her profile page (/in/<id>/) is loaded as a person would, and the ONE visible
«Enviar mensaje» control of its top card is clicked. That page is the only one that says her degree next to the control
that writes to her, and it is the same kind of navigation the service already does for a job (solicitudes.py). The
messaging URLs were not used: an existing thread's needs its thread id (and there is none before a first message), and
the compose URL's parameters are something this code would have to invent.

WHAT WAS OBSERVED ON THE REAL ACCOUNT, 2026-12-28 (one probe, on one 1st-degree connection whose thread was empty;
nothing was typed). Everything else below is INFERRED and says so where it is written (MARKUP, OBSERVED, INFERRED):
- The profile is server-driven: no <h1> at all. Her name is an <h2> that reads exactly as the tab's title without
  « | LinkedIn». The top card has no stable class or id: it is found from that name (LIB's `card`): the nearest thing
  above the name that holds a control worded «Enviar mensaje». That control is an <a href="/messaging/compose/?…">
  with no accessible name of its own; the same control of OTHER people's cards on the page is labelled «Enviar mensaje
  a <otra persona>», and a second copy of hers sits in a sticky bar that cannot be clicked while the page is at its top.
- Her degree is a <p> whose own text is «· 1er», right after the name (other people's cards carry «· 3er»).
- The click does not navigate. The conversation opens in the OPEN shadow root of <div id="interop-outlet">, where
  document.querySelector is blind: every script here walks the page through LIB's `every`, which goes into open
  shadow roots. It is LinkedIn's long-standing overlay: div.msg-overlay-conversation-bubble[role=dialog], here with
  --is-compose (a draft: the thread had no message). In that state its header's title is NOT her name (a fixed
  «new message» title): she is named by the ONE recipient pill (a button whose text is her name, labelled «Eliminar a
  <nombre>») and by her card (.msg-s-profile-card, with links to /in/…). There is no message list, no <li> and no
  <time> in it: that, with her card, is what an empty thread looks like.
- The text box is div.msg-form__contenteditable[contenteditable=true][role=textbox] («Escribe un mensaje…»), the send
  control button.msg-form__send-button[type=submit], «Enviar», DISABLED while the box is empty.
- The bubble's close control reads «Cierra el borrador de la conversación» (the old wording here did not match it, so
  that probe left the draft open).
OBSERVED 2027-01-01 (two read-only probes on one 1st-degree connection; nothing was clicked): her <h2> wrote a nickname
in brackets that the tab's title leaves out («Nombre (Apodo) Apellido» against «Nombre Apellido»). Read exactly, her
name was then found only in the bar that repeats it at the top of the page, whose own copy of the control cannot be
clicked: the nearest thing above THAT name holding a control was the whole page (9 levels), other people's suggestions
included, and the card refused (other_profiles_in_scope). A heading is now read without what it writes in brackets
(LIB's `alike`), so the card is found from her own heading again; `card.headings` says how many of the places her name
was found in are headings. NOT observed for such a profile: how the draft's recipient pill writes her name (`owner`
still compares it exactly: if it carries the nickname, the bubble is not taken for hers and nothing is typed).
NOT OBSERVED, and so still a guess that fails closed: a thread WITH messages (its list, its items, whose each one is,
its header, how its close control reads), the send control once there is text, what the bubble shows while it loads,
a wall, and everything after a click on send. The probe's `digest.events` and `digest.lists` describe exactly those
elements, so ONE probe on a contact with history (ideally with messages of both) settles them.

Two operations (cuenta.Account._send_message runs them under the account's lock, stop flag, pacing and budgets):
- probe: opens the box and describes it. Types nothing, sends nothing. Opening a thread may mark her unread messages as
  read, as it does for a person; the caller should know from the inbox reads that there are none.
- ready + send: checks the screen and the thread against the caller's expectation, types the text, clicks send ONCE and
  then looks for the text in the thread. Not seen = the caller is told it is uncertain: never a success, never a second
  click.

Message contents never leave the page: the text typed and the thread's last message are compared inside it, and the
digest carries tags, roles, labels and classes, with text only for buttons and times.

What ties a send to HER and to the thread as the caller described it (each fails closed):
- the open bubble must name her (`owner`). A draft: exactly one recipient pill, reading as her name. A thread: its
  header naming her. A link to a profile in the header or in her card must be hers (the address the page landed on,
  or the profile id the clicked control itself carried: WHOSE); one that is known to be someone else's refuses. A
  bubble of someone else that pops up meanwhile is never typed into;
- the thread must say it finished loading (`loading`, `fresh`, two equal looks) before it is believed;
- every message in it must be positively the account's or hers (`mine`, `theirs`): one that is neither refuses;
- the keyboard focus must be inside her composer before and after the typing (read through the shadow root).

The proof after the click, two ways (the answer says which, `proof`):
- direction: the text is the thread's last message marked as the account's, one more than before;
- sole: ONLY for a thread proven empty before the click (expect 'empty'): the thread now holds exactly ONE message,
  it is not marked as hers, and it reads exactly as the text typed. It exists because how the overlay marks the
  account's own messages has never been seen (`mine` is a placeholder), and without it a first message could go out
  and never be proven. The second of a pair still needs `mine`: until a probe shows it, it refuses before typing.

selectors(): the operator's corrections of MARKUP from <datos>/mensajes-selectores.json, read at each operation, so a
corrected selector needs no build and no restart. For the calibration only.

WHAT CI DOES NOT EXERCISE: the in-page scripts below (VALID, READY, LOOK, WHOSE, PICK, OPENED, LOADED, SENT, DIGEST,
OUTLINE, CARD) run only in a real browser. The tests that run in CI replace the page with a fake that answers as those
scripts are meant to; they prove the decisions taken on the scripts' answers, not the scripts. Of this file, only LIB's
walk of the page, its `card` rule (then called the probe's «second look») and OUTLINE ran on the real account, once;
the conversation's reading (SEE) is written from what that run showed and has not run in any browser.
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
POLL = 400  # ms between two runs of a waited in-page script: each walks the whole page, so never every frame
SLOW = 15000  # the profile hydrates and the box opens slower on the production server (solicitudes.SLOW)
BUDGET = 90.0  # seconds one operation may take in the page (cuenta.Account's own timeout; the backend waits 110 s)
TYPING_MS = 12000  # a whole text is typed within about this long when its length allows
KEY_MS = (20, 110)  # per key, before jitter
KEY_OVERHEAD_MS = 20  # what the driver adds per key on the 1 vCPU server (ASSUMED, generous)
JITTER = (0.8, 1.2)
PROFILE_ID = re.compile(r'ACo[A-Za-z0-9_\-]{10,100}')
OWNERS = ('link', 'name')  # how a bubble's header may name her

# --- What the steps look for. One place: correct these from a probe, nothing else needs to change ------------------------
# OBSERVED: seen in the probe of 2026-12-28 on the real account (a 1st-degree connection, an empty thread, nothing
# typed). INFERRED: NOT a claim about real markup; LinkedIn's long-standing overlay (the one that probe found) is
# believed to write it so, and nothing has shown it. A wrong key fails closed: a control that is missing or repeated
# refuses, and a thread that cannot be read is never taken for an empty one (`hints`).
MARKUP = {
    # --- her profile (wordings: the top card has no class or id to hang from, LIB's `card` finds it from her name) ------
    # The whole accessible name, or the whole text, of the control that writes to her. Observed: «Enviar mensaje».
    'message': r'^(message|enviar mensaje|mensaje)$',
    # How that control's accessible name starts when it names somebody («Enviar mensaje a Bea», on other people's cards).
    'message_label': r'^(message |enviar mensaje a )',
    # A degree mark, whole («· 1er», «· 1st», «2º», «· 3», «Contacto de 1er grado»): its first group is the digit.
    'degree': r'^\s*(?:·\s*)?(?:contacto de |conexión de )?([123])(?:st|nd|rd|er|do|\.?[º°])\+?'
              r'(?: degree connection| grado)?\s*$|^\s*·\s*([123])\+?\s*$',
    # What a profile that cannot be written to shows instead. Inferred.
    'connect': r'^(conectar|connect|invita a .{1,80} a conectar|invite .{1,80} to connect)\b',
    # --- the conversation: a bubble over the page, inside the open shadow root of #interop-outlet -----------------------
    'box': '.msg-overlay-conversation-bubble',
    # The bubble is a draft: no thread with her yet, she is a recipient pill and the header does not name her.
    'compose': '.msg-overlay-conversation-bubble--is-compose',
    # Its header. In a thread (inferred) it must carry her name or a link to her profile.
    'header': '.msg-overlay-conversation-bubble-header',
    # A draft's recipients: one pill each. Exactly one, reading as her name.
    'recipient': '.msg-connections-typeahead__top-fixed-section .artdeco-pill',
    # The text box inside the bubble, and its send control.
    'composer': '.msg-form__contenteditable[contenteditable="true"][role="textbox"]',
    'send': '.msg-form__send-button',
    # The thread: its list, one item per message, and where an item keeps its text. Inferred: the observed thread had
    # no message and no list at all.
    'list': '.msg-s-message-list',
    'event': '.msg-s-event-listitem',
    'body': '.msg-s-event-listitem__body',
    # Whose a message is: an item that matches neither (or both) refuses. LinkedIn marks only the other person's
    # items; the account's own carry no class of their own (probe of 29/12/2026 on a thread with history: with this
    # selector, 10 of the account, 4 of hers, none unknown).
    'theirs': '.msg-s-event-listitem--other',
    'mine': '.msg-s-event-listitem:not(.msg-s-event-listitem--other)',
    # Her card, which an empty thread shows where the messages would be: with no list item and no time in the bubble,
    # the positive sign of an empty thread.
    'fresh': '.msg-s-profile-card',
    # What the bubble shows while its thread is still loading. Inferred.
    'loading': '.artdeco-loader, [role="progressbar"]',
    # What closes the bubble, by its name. Observed on a draft: «Cierra el borrador de la conversación». A thread's
    # («Cierra tu conversación con …») is inferred.
    'close': r'^(cierra|cerrar) (el borrador de (la|tu) conversaci[oó]n|(tu|la) conversaci[oó]n|tu borrador)'
             r'|^close (your )?(draft )?conversation|^close your draft',
    # The same control by its place, for a wording `close` does not know: the header's one control that is not the
    # one that minimizes. Used only when exactly one matches.
    'closer': '.msg-overlay-conversation-bubble-header .msg-overlay-bubble-header__control'
              ':not(.msg-overlay-conversation-bubble__expand-btn)',
    # A wall instead of a box: a dialog that sells InMail or Premium. Inferred. (The bubble itself is a role=dialog:
    # it and what it holds never count as one.)
    'dialog': '[role="dialog"], dialog[open], .artdeco-modal',
    'inmail': r'\binmail\b',
    'premium': r'\bpremium\b',
}
OBSERVED = ('message', 'message_label', 'degree', 'box', 'compose', 'header', 'recipient', 'composer', 'send', 'fresh',
            'close', 'closer')
INFERRED = ('connect', 'list', 'event', 'body', 'theirs', 'mine', 'loading', 'dialog', 'inmail', 'premium')
REGEXES = ('message', 'message_label', 'degree', 'connect', 'close', 'inmail', 'premium')  # wordings, not CSS selectors

# --- Corrections without a new image: <datos>/mensajes-selectores.json ----------------------------------------------------
# For the calibration only: each probe on the real account shows what a key should have been, and a corrected key takes
# effect at the next operation, with no build and no restart of the service (which holds the LinkedIn session). Once the
# selectors are proven they are moved into MARKUP above and the file is deleted. The file is the operator's, in the
# data volume: no caller of the service can send a selector. Read at each operation; a file that is not exactly a JSON
# object of known keys and short strings refuses the operation (probe and send alike) before anything opens.
OVERRIDES = 'mensajes-selectores.json'
OVERRIDE_BYTES, OVERRIDE_CHARS = 16384, 300


class BadOverrides(Exception):
    """The corrections file exists and cannot be used whole: nothing is opened until someone mends or deletes it."""


def selectors(data):
    """What the steps look for, and which keys the data folder's file corrected: (dict, sorted keys). No file: MARKUP
    as written here. Raises BadOverrides for a file that cannot be read, is not a JSON object, names a key
    this code does not have, or gives one something else than a short one-line string (a wording must also compile)."""
    base = dict(MARKUP)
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

# --- LIB: the walk of the page, and her top card, WITHOUT any CSS selector of MARKUP ---------------------------------
# The first probe on the real account (2026-12-28) found no top card with a selector, and since every other reading
# hung from it, the answer said nothing about the real markup. LIB hangs from nothing: it walks the whole page (open
# shadow roots and same-origin frames included) and finds what a person would look for. The only keys it takes from
# the selectors are wordings (`message`, `message_label`, `degree`, `connect`, `close`), and a wording that is not a
# regular expression only shows in `errors`.
#
# Every in-page script starts with LIB, so the control that is described, the one that is decided on and the one that
# is clicked are found by the same code, by the probe and by a send alike. Its `card` rule is the one that ran on the
# real account on 2026-12-28 (then the probe's «second look») and clicked her control, and no other.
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
  const MESSAGE = rx('message'), LABEL = rx('message_label'), DEGREE = rx('degree'), CONNECT = rx('connect'), CLOSE = rx('close');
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
  // A name without what it writes in brackets. The tab's title leaves a nickname out («Ana Ficticia») where the top
  // card's heading writes it («Ana (Anita) Ficticia»): observed 2027-01-01. Nothing else is forgiven.
  const plain = s => norm(norm(s).toLowerCase().replace(/\([^()]*\)/g, ' '));
  const alike = (text, name) => { const p = plain(text); return p.length >= 2 && p === plain(name); };
  const heading = e => e.tagName === 'H1' || e.tagName === 'H2';
  // Where that name is written in the first 900 px: an element one of whose own pieces of text is exactly the name,
  // or a heading that reads so (`alike`).
  const holds = (e, name) => { for (const n of e.childNodes) if (n.nodeType === 3 && norm(n.nodeValue).toLowerCase() === name) return true; return false; };
  const written = name => every.filter(e => (holds(e, name) || (heading(e) && alike(e.innerText, name))) &&
    shown(e) && !inside(e).includes('frame') && rect(e)[1] < 900);
  // Her top card: the ONE control that writes to the person of this profile, by wording alone, and only when the
  // page leaves no doubt. Every count is in the report, so a «no» explains itself.
  // - the page is a profile (/in/<id>/) and says whose (`whose`), and that name is written on the page (`names`;
  //   `headings`: how many of those are headings. None means her card's heading was not recognized and the name was
  //   found elsewhere, as in the bar that repeats it: the scope then grows to the page and the card refuses);
  // - candidates: visible buttons and links in the first 900 px that a person could click now, outside frames, whose
  //   name is the message wording; one whose name starts like «Message …» and names somebody else is left out;
  // - the card (`scope`): the nearest thing above her name (12 levels at most) that holds a candidate, or a control
  //   worded as connecting (so a profile that only offers to connect is still read). «click» only when it holds
  //   exactly one candidate, no link to anybody else's profile, and from one to four degree marks that all say 1.
  // `pick`: the card's one candidate, whatever her degree reads (who clicks it decides on the report).
  const card = () => {
    const report = {decision: '', profile: false, name_from: '', names: 0, candidates: 0, other_person: 0, in_scope: 0,
                    headings: 0, connect: 0, levels: 0, others: 0, marks: 0, badges: 0, near: [], found: [], open: opened()};
    const out = {report, pick: null, scope: null, who: ''};
    const landed = (/^\/in\/([^\/]+)\/?$/.exec(location.pathname) || [])[1] || '';
    report.profile = !!landed;
    let who = {from: '', name: ''}, names = [];
    for (const w of whose()) { const n = written(w.name); if (n.length) { who = w; names = n; break; } }
    out.who = who.name;
    report.name_from = who.from;
    report.names = names.length;
    report.headings = names.filter(heading).length;
    const all = marks();
    report.marks = all.length;
    const reach = e => isControl(e) && shown(e) && !inside(e).includes('frame') && rect(e)[1] < 900 && hit(e);
    let cands = innermost(every.filter(e => isControl(e) && named(e) && reach(e)));
    const other = cands.filter(e => { const l = norm(e.getAttribute('aria-label')).toLowerCase(); return LABEL.test(l) && who.name && !l.includes(who.name); });
    report.other_person = other.length;
    cands = cands.filter(e => !other.includes(e));
    report.candidates = cands.length;
    const joins = innermost(every.filter(e => isControl(e) && CONNECT.test(norm(e.getAttribute('aria-label')) || norm(e.innerText)) && reach(e)));
    const anchors = [...cands, ...joins];
    const done = why => { report.decision = why; return out; };
    if (!landed || PAGE_TALK) return done('not_profile');
    if (!who.name) return done('no_name');
    if (!anchors.length) return done('none');
    let scope = null, levels = 0, apart = false;
    for (const n of names) {
      let p = n;
      for (let i = 1; i <= 12 && (p = up(p)); i++) {
        if (anchors.some(c => p.contains(c))) {
          if (!scope || scope.contains(p)) { scope = p; levels = i; }
          else if (!p.contains(scope)) apart = true;  // her name is written in two places that each hold a control
          break;
        }
      }
    }
    if (!scope) return done('none_near_name');
    if (apart) return done('ambiguous_name');
    out.scope = scope;
    report.levels = levels;
    const mine = cands.filter(c => scope.contains(c));
    report.in_scope = mine.length;
    report.connect = joins.filter(c => scope.contains(c)).length;
    report.found = mine.slice(0, 3).map(e => control(e, true));
    let own_id = landed;
    try { own_id = decodeURIComponent(landed); } catch (x) {}
    own_id = own_id.toLowerCase();
    report.others = [...scope.querySelectorAll('a[href]')].filter(l => { const m = member(address(l)); return m && m !== own_id; }).length;
    const near = all.filter(m => scope.contains(m.e));
    report.badges = near.length;
    report.near = near.slice(0, 6).map(m => ({tag: m.e.tagName.toLowerCase(), text: m.text, digit: m.digit, chain: chain(m.e)}));
    if (mine.length === 1) out.pick = mine[0];
    if (!mine.length) return done('none_in_card');
    if (mine.length !== 1) return done('ambiguous');
    if (report.others) return done('other_profiles_in_scope');
    if (!near.length) return done('no_degree');
    if (near.length > 4) return done('degree_unclear');
    if (near.some(m => m.digit !== '1')) return done('not_first');
    report.decision = 'click';
    return out;
  };
"""

# Runs in the page, for the probe only: what the page is made of. Capped at about 250 elements (20 headings, 150 controls, 10 degree marks, 30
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
    return every.filter(heading).slice(0, 20).map(e => {
      const t = talk(e), text = norm(e.innerText || e.textContent), o = {tag: e.tagName.toLowerCase()};
      if (!t) o.text = text.slice(0, 60); else { o.talk = true; o.len = text.length; }
      if (who.some(n => alike(text, n))) o.is_name = true;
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

# --- The conversation, read through LIB's walk of the page (open shadow roots included) -----------------------------------
# SEE is the part LOOK, PICK, OPENED, LOADED, SENT, READY, WHOSE and DIGEST share after LIB, so the bubble that is read,
# the one whose controls are picked and the one described are found by the same code. Counts, states and directions
# only: the texts compared (`text`) never come back. Texts are compared line by line (spaces inside a line collapsed,
# blank lines dropped: the editor's own paragraphs add them).
#
# `a.ids` (WHOSE): the profile ids the clicked «Enviar mensaje» control itself carried for her, lower case. With the
# address the page landed on, they are what a link to «her» profile may point to.
SEE = r"""
  const lines = s => (s || '').replace(/\r/g, '').split('\n').map(l => l.replace(/[ \t\u00a0]+/g, ' ').trim())
    .filter(l => l).join('\n');
  const q = sel => every.filter(e => !inside(e).includes('frame') && e.matches(sel));
  const within = (root, sel) => root ? [...root.querySelectorAll(sel)] : [];
  const label = e => norm(e.getAttribute('aria-label')) || norm(e.innerText);
  const seen = card(), who = seen.who;
  const ACO = /^aco[a-z0-9_\-]{10,100}$/;
  const here = (() => { try { return member(new URL(location.href)); } catch (x) { return ''; } })();
  const known = [here, ...(Array.isArray(a.ids) ? a.ids : [])].filter(x => x);
  const acoKnown = known.some(x => ACO.test(x));
  const hers = id => known.includes(id);
  const boxes = q(a.box).filter(shown);
  // The bubble is itself a role=dialog: it, and anything inside it, is never a wall.
  const dialogs = q(a.dialog).filter(shown).filter(d => !boxes.some(b => b === d || b.contains(d)));
  // Whom a bubble names. link: every profile link of its header and of her card is hers. name: her name, as the
  // profile's own title writes it, is the draft's ONE recipient pill or is written in the thread's header. other: it
  // names somebody else, or a link in it is known to be somebody else's. unknown: it names nobody that can be read.
  // A link to a profile id (ACo…) when none of hers is known says nothing either way: her name must then do.
  const owner = box => {
    const headers = within(box, a.header).filter(shown);
    const header = headers.length === 1 ? headers[0] : null;
    const compose = box.matches(a.compose);
    const pills = within(box, a.recipient).filter(shown);
    const cards = within(box, a.fresh).filter(shown);
    const links = [header, ...cards].flatMap(r => within(r, 'a[href]')).map(l => member(address(l))).filter(x => x);
    const names = within(header, 'h1, h2, h3, h4, a, span').map(e => norm(e.innerText).toLowerCase()).filter(x => x);
    const named = !!who && (compose ? pills.length === 1 && norm(pills[0].innerText).toLowerCase() === who : names.includes(who));
    const against = links.some(id => !hers(id) && (!ACO.test(id) || acoKnown));
    let is = 'unknown';
    if (!header) is = 'unknown';
    else if (compose && pills.length !== 1) is = pills.length ? 'other' : 'unknown';
    else if (against) is = 'other';
    else if (compose && !named) is = 'other';
    else if (links.length && links.every(hers)) is = 'link';
    else if (named) is = 'name';
    else if (links.length || names.length) is = 'other';
    return {is, headers: headers.length, compose, pills: pills.length, links: links.length};
  };
  const HERS = ['link', 'name'];
  const look = () => {
    const r = seen.report;
    const digits = [...new Set(r.near.map(m => m.digit))];
    const owners = boxes.map(owner);
    const box = boxes.length === 1 ? boxes[0] : null;
    const own_ = box ? owners[0] : {is: 'unknown', headers: 0, compose: false, pills: 0, links: 0};
    const composers = q(a.composer).filter(shown);
    const selling = norm(dialogs.map(d => d.innerText).join(' ')).slice(0, 4000);
    const fields = within(box, a.composer).filter(shown);
    const composer = fields.length === 1 ? fields[0] : null;
    const sends = within(box, a.send).filter(shown);
    const events = within(box, a.event);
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
    // Whatever looks like thread content and is not a recognized message: a list item or a time outside the form,
    // her card and the header. An empty thread has none (observed).
    const hints = within(box, 'li, time, [role="listitem"]').filter(
      e => !e.closest(a.event) && !e.querySelector(a.event) && !e.closest('form') && !e.closest(a.fresh) && !e.closest(a.header));
    // The focus, through the shadow root: document.activeElement stops at its host.
    let active = document.activeElement;
    for (let i = 0; i < 10 && active && active.shadowRoot && active.shadowRoot.activeElement; i++) active = active.shadowRoot.activeElement;
    return {
      where: location.pathname.split('/').slice(0, 2).join('/'),
      card: r.decision,
      top: seen.scope ? 1 : 0,
      badges: r.badges,
      degree: r.badges >= 1 && r.badges <= 4 && digits.length === 1 ? digits[0] : '',
      buttons: r.in_scope,
      connect: r.connect,
      others: r.others,
      boxes: boxes.length,
      hers: owners.filter(o => HERS.includes(o.is)).length,
      headers: own_.headers,
      owner: own_.is,
      compose: own_.compose,
      pills: own_.pills,
      links: own_.links,
      composers: composers.length,
      in_box: fields.length,
      dialogs: dialogs.length,
      wall: new RegExp(a.inmail, 'i').test(selling) ? 'inmail' : new RegExp(a.premium, 'i').test(selling) ? 'premium' : '',
      lists: within(box, a.list).length,
      loading: within(box, a.loading).filter(shown).length,
      fresh: within(box, a.fresh).filter(shown).length,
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
      last_same: events.length && text !== null ? said(events[events.length - 1]) === text : null,
      events: rows.slice(-20),
      hints: hints.length,
      errors: errors.length,
    };
  };
  // The ONE visible control of a kind, or null (none, or more than one). message: the top card's, and only when
  // `card` said «click» (message_forced: whatever her degree reads, for the probe's --aunque-no-sea-contacto; even
  // then never with two controls or with other people's profiles beside it). composer, send: of the one open bubble.
  // close: of the n-th open bubble; close_other: of the first open bubble that does not name her.
  const pickOf = (which, n) => {
    let found = [];
    if (which === 'message' || which === 'message_forced') {
      const r = seen.report;
      const sure = r.in_scope === 1 && !r.others && (which === 'message_forced' || r.decision === 'click');
      return sure ? seen.pick : null;
    }
    if (which === 'close' || which === 'close_other') {
      const pool = which === 'close' ? boxes : boxes.filter(b => !HERS.includes(owner(b).is));
      const box = pool[n || 0] || null;
      found = within(box, 'button').filter(shown).filter(e => CLOSE.test(label(e)));
      if (!found.length) found = within(box, a.closer).filter(shown);
    } else if (boxes.length === 1) {
      found = within(boxes[0], which === 'composer' ? a.composer : a.send).filter(shown);
    }
    return found.length === 1 ? found[0] : null;
  };
"""

LOOK = '(a) => {' + LIB + SEE + ' return look(); }'

# Runs in the page before anything is read: her top card is there, with a degree mark.
READY = '(a) => {' + LIB + SEE + ' const s = look(); return s.top === 1 && s.badges > 0; }'

# Runs in the page right before the click: the profile ids the one control about to be clicked carries for her (its
# address's `recipient` and `profileUrn`), lower case. They stay in this process's memory for the operation (never
# stored, logged or answered) and go back to the page as `a.ids`.
WHOSE = '(a) => {' + LIB + SEE + r"""
  const out = new Set();
  const u = seen.pick && seen.pick.hasAttribute('href') ? address(seen.pick) : null;
  if (u) for (const k of ['recipient', 'profileUrn']) for (const v of u.searchParams.getAll(k))
    for (const m of (v.match(/ACo[A-Za-z0-9_\-]{10,100}/g) || [])) out.add(m.toLowerCase());
  return [...out].slice(0, 4);
}"""

PICK = '([a, which, n]) => {' + LIB + SEE + ' return pickOf(which, n); }'

# Runs in the page BEFORE the click: LinkedIn's messaging layer is loaded. Observed on the real account, 29/12/2026: the
# layer (aside#msg-overlay inside the open shadow root of #interop-outlet) arrives seconds after the profile; the host
# held 6 elements without it and 66 with it. A click before it is there either does nothing or follows the control's
# own link to the full-page /messaging/compose/, so no click is made until the layer is in the page.
OVERLAY = """() => { const host = document.querySelector('#interop-outlet');
  const root = host && host.shadowRoot; return !!(root && root.querySelector('#msg-overlay')); }"""
LAYER = 25000  # ms the messaging layer is waited for before the click
STILL = 6  # pairs of looks a thread is given to stop changing

# Runs in the page after the click on the top card's control: something answered it.
OPENED = '(a) => {' + LIB + SEE + r""" return boxes.length > 0 || dialogs.length > 0 || !/^\/in\//.test(location.pathname); }"""

# Runs in the page: the thread said it finished loading (nothing spinning, and either messages or the empty thread's own
# sign), and the proof after a send (`a.count`: the account's messages before; `a.blank`: the thread was proven empty
# before the click, so ONE message that reads as the text and is not hers is the proof too).
LOADED = '(a) => {' + LIB + SEE + ' const s = look(); return s.boxes === 1 && s.in_box === 1 && !s.loading && (s.messages > 0 || s.fresh > 0); }'
SENT = '(a) => {' + LIB + SEE + r"""
  const s = look();
  if (!HERS.includes(s.owner) || s.empty !== true) return false;
  if (s.unknown === 0 && s.last_mine === true && s.from_me === a.count + 1) return true;
  return a.blank === true && a.count === 0 && s.messages === 1 && s.from_member === 0 && s.last_same === true;
}"""

# Runs in the page, for the probe only: what the markup looks like, so MARKUP can be corrected. Per element: depth,
# tag, role, test ids, classes, type, state; `link: in` on a link to a profile (never its address).
# Capped: 150 elements per area, 3 areas of each kind, 80 characters per label, 40 per text.
# - Accessible names (aria-label): in the profile's top card, of every element (they may carry her name). In the
#   conversation, around a text box and in a dialog, ONLY of buttons, inputs and text boxes: a message, or its sender's
#   line, could sit in any other label.
# - Text: only of buttons and button-like links outside list items, of times, and of a short «1er»-like mark. Never of
#   a paragraph, a heading or a list item (a message is one).
# - `events` and `lists`: what MARKUP has never been checked against. `lists`: every list in the bubble (tag, role,
#   classes, how many children). `events`: the first 2 and last 4 of the thread's items (what `event` matches, or else
#   the bubble's list items), each with its parent's classes, whether it matches `theirs`, `mine` and holds a `body`,
#   and up to 30 elements inside it as tag, role, test ids and classes ALONE: no name, no text, of anything.
DIGEST = '(a) => {' + LIB + SEE + r"""
  const TAGS = ['BUTTON', 'A', 'FORM', 'TEXTAREA', 'INPUT', 'TIME', 'UL', 'OL', 'LI', 'H1', 'H2', 'H3', 'H4', 'SECTION',
                'HEADER', 'FOOTER', 'ASIDE', 'DIALOG'];
  const MARK = /^\s*·?\s*[123]\s*(er|st|nd|rd|º|\.º|°)?\+?\s*$/;
  const klass = (e, n) => cut(typeof e.className === 'string' ? e.className : '', n);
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
    put('class', klass(e, 160));
    put('type', cut(e.getAttribute('type'), 20));
    if (e.tagName === 'A' && member(address(e))) out.link = 'in';
    if (e.getAttribute('contenteditable')) out.editable = e.getAttribute('contenteditable');
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') out.disabled = true;
    if (!shown(e)) out.hidden = true;
    const buttonish = e.tagName === 'BUTTON' || e.getAttribute('role') === 'button';
    if (e.tagName === 'TIME') { put('text', cut(e.innerText, 40)); put('datetime', cut(e.getAttribute('datetime'), 40)); }
    else if (buttonish && !item) put('text', cut(e.innerText, 40));
    else if (!talk && !e.children.length && MARK.test(e.innerText || '')) { out.degree_like = true; put('text', cut(e.innerText, 12)); }
    return out;
  };
  const digest = (root, talk) => {
    const out = [];
    for (const e of [root, ...root.querySelectorAll('*')]) {
      const marked = e.hasAttribute('role') || e.hasAttribute('aria-label') || e.hasAttribute('contenteditable') ||
        IDS.some(k => e.hasAttribute(k)) || (!talk && !e.children.length && MARK.test(e.innerText || ''));
      if (e === root || TAGS.includes(e.tagName) || marked) out.push(node(e, root, talk));
      if (out.length >= 150) break;
    }
    return out;
  };
  // Wherever a text box is, whatever MARKUP says: its nearest ancestor that also holds a button.
  const around = [];
  for (const e of q('[contenteditable="true"], [role="textbox"], textarea').filter(shown)) {
    let p = e.parentElement;
    for (let i = 0; i < 10 && p && !(p.querySelector('button') && p.querySelectorAll('*').length > 12); i++) p = p.parentElement;
    for (let i = 0; i < 4 && p && p.parentElement && p.parentElement.querySelectorAll('*').length <= 400; i++) p = p.parentElement;
    if (p && !around.includes(p) && !around.some(r => r.contains(p))) around.push(p);
  }
  // A thread's item, with nothing a person wrote: structure alone.
  const bare = (e, root) => {
    let depth = 0;
    for (let p = e; p && p !== root; p = p.parentElement) depth++;
    const out = {d: depth, tag: e.tagName.toLowerCase()};
    const put = (k, v) => { if (v) out[k] = v; };
    put('role', cut(e.getAttribute('role'), 40));
    for (const k of IDS) put(k, cut(e.getAttribute(k), 80));
    put('class', klass(e, 160));
    if (e.tagName === 'TIME' && e.hasAttribute('datetime')) out.dated = true;
    if (e.tagName === 'A' && member(address(e))) out.link = 'in';
    return out;
  };
  const item = e => {
    const o = {tag: e.tagName.toLowerCase(), class: klass(e, 200), parent: e.parentElement ? e.parentElement.tagName.toLowerCase() + ' ' + klass(e.parentElement, 160) : '',
               chain: chain(e), theirs: false, mine: false, body: false};
    try { o.theirs = e.matches(a.theirs); o.mine = e.matches(a.mine); o.body = !!e.querySelector(a.body); } catch (x) {}
    o.inside = [...e.querySelectorAll('*')].slice(0, 30).map(c => bare(c, e));
    return o;
  };
  const events = boxes.slice(0, 2).map(b => {
    let found = within(b, a.event), by = 'event';
    if (!found.length) { by = 'li'; found = within(b, 'li, [role="listitem"]').filter(e => !e.closest('form') && !e.closest(a.header)); }
    const some = found.length > 6 ? [...found.slice(0, 2), ...found.slice(-4)] : found;
    return {by, total: found.length, items: some.map(item)};
  });
  const lists = boxes.slice(0, 2).map(b => within(b, 'ul, ol, [role="list"]').slice(0, 10).map(l => (
    {tag: l.tagName.toLowerCase(), role: cut(l.getAttribute('role'), 40), class: klass(l, 160), children: l.children.length,
     in_form: !!l.closest('form'), list: (() => { try { return l.matches(a.list); } catch (x) { return false; } })()})));
  return {
    top: seen.scope ? digest(seen.scope, false) : [],
    boxes: boxes.slice(0, 3).map(r => digest(r, true)),
    headers: boxes.slice(0, 3).flatMap(b => within(b, a.header)).slice(0, 3).map(r => digest(r, true)),
    editables: around.slice(0, 3).map(r => digest(r, true)),
    dialogs: dialogs.slice(0, 2).map(r => digest(r, true)),
    events: events,
    lists: lists,
  };
}"""
NO_DIGEST = {'top': [], 'boxes': [], 'headers': [], 'editables': [], 'dialogs': [], 'events': [], 'lists': []}

# Runs in the page, for the probe only: how `card` decided about her top card (every count, so a «no» explains itself).
CARD = '(a) => {' + LIB + r"""
  const report = card().report;
  report.errors = errors.slice(0, 20);
  return report;
}"""


# What `probe` answers with when the screen could not be read at all (LOOK itself failed): nothing was seen.
BLANK = {'where': '', 'card': '', 'top': 0, 'badges': 0, 'degree': '', 'buttons': 0, 'connect': 0, 'others': 0, 'boxes': 0,
         'hers': 0, 'headers': 0, 'owner': 'unknown', 'compose': False, 'pills': 0, 'links': 0, 'composers': 0, 'in_box': 0,
         'dialogs': 0, 'wall': '', 'lists': 0, 'loading': 0, 'fresh': 0, 'sends': 0, 'enabled': None, 'focused': None,
         'empty': None, 'typed': None, 'messages': 0, 'from_me': 0, 'from_member': 0, 'unknown': 0, 'last': None,
         'last_mine': None, 'last_same': None, 'events': [], 'hints': 0, 'errors': 0}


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
        # What the steps look for: MARKUP, with the data folder's corrections on top (selectors()).
        self.sel, self.overrides = dict(selectors or MARKUP), sorted(overrides)
        self.invalid = False  # a corrected selector the browser itself refused: nothing is looked for with it
        self.state = None  # the last look at the screen
        self.landed = ''  # where her profile's address ended: /in/<public id>/
        self.ids = []  # her profile ids as the clicked control carried them (WHOSE), lower case; never stored or answered
        self.clicked = False  # the top card's control was clicked: the page may hold her box now
        self.blank = False  # the thread was proven empty before typing: what the `sole` proof needs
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

    def args(self, text=None, **more):
        """What every in-page script is given: the selectors, her profile ids, and the text to compare (never returned)."""
        return {**self.sel, 'text': text, 'ids': list(self.ids), **more}

    async def look(self, text=None):
        self.state = await self.tab.evaluate(LOOK, self.args(text))
        return self.state

    async def pick(self, which, n=0):
        return (await self.tab.evaluate_handle(PICK, [self.args(), which, n])).as_element()

    async def whose(self):
        """Her profile ids as the control about to be clicked carries them, with the one asked for when it is one. An
        empty list when they cannot be read: her name alone must then tie the bubble to her."""
        asked = self.path.strip('/').split('/')[-1]
        found = [asked.lower()] if PROFILE_ID.fullmatch(asked) else []
        try:
            read = await self.tab.evaluate(WHOSE, self.args())
            found += [i.lower() for i in read if isinstance(i, str) and PROFILE_ID.fullmatch(i)]
        except Exception:
            pass
        return sorted(set(found))[:5]

    # --- opening ---------------------------------------------------------------------------------------------------------
    async def open(self, lenient=False, force=False):
        """Her profile, then her message box, loaded and checked. Raises Changed, Refusal or pagina.Stop; self.state is
        the last look either way. `lenient` (the probe): a failed check does not end the visit while the box can still
        be opened, so one probe shows the whole screen; the first failure is raised at the end. Even so, «Enviar
        mensaje» is only clicked on someone read as 1st degree (elsewhere it may open an InMail composer), unless
        `force`; and never when the top card holds two such controls or other people's profiles."""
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
            await self.tab.wait_for_function(READY, arg=self.args(), timeout=SLOW, polling=POLL)
        except Exception:
            pass  # judged below: no top card is a changed screen
        await self.guard()
        state = await self.look()
        if state['boxes']:
            # A conversation left open by an earlier operation (or by a person): hers must be the only one.
            closed = await self.close()
            if not closed or (await self.look())['boxes']:
                fail(Changed(f'Ya había {state["boxes"]} conversaciones abiertas en la página y no se pudieron cerrar.'))
            state = self.state
        first = degree(state['degree'])
        if not state['top']:
            fail(Changed(f'No se reconoce la cabecera del perfil ({state["card"] or "sin leer"}).'))
        elif state['others']:
            fail(Changed(f'Junto al control de mensaje hay enlaces a perfiles de otras personas ({state["others"]}).'))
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
        button = await self.pick('message_forced' if force else 'message')
        if button is None:
            raise problem or Changed('El control «Enviar mensaje» cambió mientras se leía.')
        self.ids = await self.whose()
        try:
            await self.tab.wait_for_function(OVERLAY, timeout=LAYER, polling=POLL)
        except Exception:
            # Nothing was clicked: without the layer the control navigates to the full-page composer.
            raise problem or Changed('La capa de mensajes de LinkedIn no terminó de cargar en la página; no se pulsó nada.')
        await self.guard()
        button = await self.pick('message_forced' if force else 'message')  # the page may have re-rendered while waiting
        if button is None:
            raise problem or Changed('El control «Enviar mensaje» cambió mientras cargaba la capa de mensajes.')
        self.clicked = True
        await button.click(timeout=TIMEOUT)
        try:
            await self.tab.wait_for_function(OPENED, arg=self.args(), timeout=SLOW, polling=POLL)
        except Exception:
            if not lenient:
                raise
            problem = problem or Changed('Nada se abrió tras pulsar «Enviar mensaje».')
        await self.guard(moved=True)
        state = await self.look()
        if state['boxes'] > 1:
            state = await self.alone()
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

    async def alone(self):
        """More than one bubble after the click: the overlay only wakes up with it (observed: hidden until then), so a
        conversation left open before may show up now. When exactly one bubble names her, the others are closed by
        their own close control. Anything else is left as it is, and the caller refuses."""
        await self.tab.wait_for_timeout(int(self.rand(900, 1500)))
        state = await self.look()
        for _ in range(3):
            if state['boxes'] <= 1 or state['hers'] != 1:
                break
            button = await self.pick('close_other')
            if button is None:
                break
            await button.click(timeout=TIMEOUT)
            await self.tab.wait_for_timeout(500)
            state = await self.look()
        return state

    async def settle(self, timeout):
        """Wait until the thread says it finished loading, then until two looks agree. A thread still loading reads as
        an empty one, so without the positive sign nothing is believed."""
        try:
            await self.tab.wait_for_function(LOADED, arg=self.args(), timeout=timeout, polling=POLL)
        except Exception:
            state = await self.look()
            raise Changed(f'La conversación no dio señal de haber terminado de cargar ({state["loading"]} cargando, '
                          f'{state["messages"]} mensajes, {state["fresh"]} señales de hilo vacío).') from None
        # A thread with history shows her card first and its messages a moment later (seen 01/01/2027: the second
        # message of a pair was refused on the first pair of looks): looked at until two looks in a row agree.
        same = ('messages', 'from_me', 'from_member', 'unknown', 'hints', 'fresh', 'loading', 'owner', 'lists')
        state = await self.look()
        for _ in range(STILL):
            before = state
            await self.tab.wait_for_timeout(int(self.rand(600, 1400)))
            state = await self.look()
            if all(before[k] == state[k] for k in same):
                return state
        raise Changed('La conversación seguía cambiando mientras se leía.')

    def check(self, state):
        """The box as a send needs it: no wall, one bubble that names her, one composer, at most one list (an empty
        thread has none) whose every message has a known direction, one send control."""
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
                          f'dueño «{state["owner"]}», {state["pills"]} destinatarios).')
        if state['in_box'] != 1 or state['composers'] != 1:
            raise Changed(f'No hay exactamente un cuadro de texto ({state["in_box"]} en la conversación, '
                          f'{state["composers"]} en la página).')
        if state['lists'] > 1 or (state['messages'] and state['lists'] != 1):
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
        """What is on screen, for whoever corrects MARKUP. Never raises for a screen it does not know: that is the
        answer (`refusal`, `reason`). Only LinkedIn pushing back raises (pagina.Stop). Types nothing; clicks only what
        opens and closes the box, and what opens it only when she reads as 1st degree or `force` says so.

        Besides what was read, the answer always carries `outline` (OUTLINE: what the page is made of, found without
        any selector of MARKUP), `card` (how her top card was decided on, count by count) and `digest`, whose `events`
        and `lists` describe the thread's items: what a probe on a contact WITH history is for."""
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
        digest = await self.describe(DIGEST) or dict(NO_DIGEST)
        card = await self.describe(CARD)
        closed = await self.close()
        return {'degree': degree(state['degree']), 'button': state['buttons'], 'clicked': self.clicked,
                'opened': state['boxes'] == 1, 'owner': state['owner'], 'compose': state['compose'],
                'wall': state['wall'] or ('connect' if not state['buttons'] and state['connect'] else ''),
                'thread': thread(state), 'composer': {'count': state['in_box'], 'empty': state['empty']},
                'send': {'count': state['sends'], 'enabled': state['enabled']},
                'counts': {k: state[k] for k in ('top', 'badges', 'connect', 'others', 'boxes', 'hers', 'headers', 'pills',
                                                 'links', 'composers', 'dialogs', 'lists', 'loading', 'fresh', 'hints')},
                'where': state['where'], 'refusal': code, 'reason': reason, 'sending': bool(sending), 'closed': closed,
                'read': read, 'overrides': list(self.overrides), 'digest': digest, 'outline': outline, 'card': card}

    async def describe(self, script):
        """One of the probe's describing scripts (OUTLINE, DIGEST, CARD), or None when it could not run: a description
        that fails never takes the rest of the answer with it."""
        try:
            return await self.tab.evaluate(script, self.args())
        except Exception:
            return None

    async def witness(self):
        """What the screen looks like when a send did not end well, for whoever mends MARKUP: the look's counts and
        flags (never a text) and the probe's digest (structure only, no message). Runs on a failure alone, before the
        box is tidied or closed; a send that goes well runs no describing script. Never raises."""
        try:
            state = await self.tab.evaluate(LOOK, self.args())
        except Exception:
            state = None
        plain = {k: v for k, v in (state or {}).items()
                 if isinstance(v, (bool, int)) or v is None or k in ('owner', 'where', 'wall')}
        return {'look': plain, 'read': state is not None, 'clicked': self.clicked, 'typed': self.typed,
                'overrides': list(self.overrides), 'digest': await self.describe(DIGEST)}

    # --- the send ----------------------------------------------------------------------------------------------------------
    async def ready(self, text, expect, count, known=None):
        """Open, check, type. Returns the send control, not clicked: nothing has left yet. `known(keys)` is the caller's
        own check of her keys once the address her profile landed on is known (it raises to refuse)."""
        state = await self.open()
        if known:
            known(self.keys())
        self.expected(state, expect, count)
        # A first message goes only into a NEW conversation's draft (both empty threads probed opened as one). A thread
        # with history shows her card before its messages, and for that moment reads as empty: it is never a draft.
        if expect == 'empty' and state['compose'] is not True:
            raise Changed('La conversación no se abrió como un borrador nuevo; no se da por vacía.')
        self.blank = expect == 'empty' and count == 0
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
        state = await self.patient(lambda s: s['focused'] is True)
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
        # The editor shows the text and enables the send control a moment after the last key: wait for it, never guess.
        state = await self.patient(lambda s: s['typed'] is True and s['enabled'] is True, text)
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

    async def patient(self, settled, text=None, tries=10):
        """The checked look, repeated every half second (5 s at most) until `settled(state)`: the page answers a click or
        a key a moment later, and one early look would refuse a screen that is right. Only waits: every check the
        caller makes on the returned state is the same, and nothing is clicked or typed here."""
        state = self.check(await self.look(text))
        for _ in range(tries):
            if settled(state):
                break
            await self.tab.wait_for_timeout(500)
            state = self.check(await self.look(text))
        return state

    async def send(self, button, text, count):
        """ONE click, then the proof, in her bubble and with the composer empty again: the text is the thread's last
        message of the account, one more than before (`direction`); or, in a thread proven empty before the click, it
        is the thread's ONE message and not hers (`sole`). Anything else raises, and the caller reports an uncertain
        write."""
        await button.click(timeout=TIMEOUT)
        await self.tab.wait_for_function(SENT, arg=self.args(text, count=count, blank=self.blank), timeout=SLOW,
                                         polling=POLL)
        await self.guard(moved=True)
        state = await self.look(text)
        direction = state['unknown'] == 0 and state['last_mine'] is True and state['from_me'] == count + 1
        sole = self.blank and count == 0 and state['messages'] == 1 and state['from_member'] == 0 \
            and state['last_same'] is True
        if state['owner'] not in OWNERS or state['empty'] is not True or not (direction or sole):
            raise Changed('El mensaje no quedó como el último de la cuenta en la conversación.')
        self.typed = False
        return {'sent': True, 'ordinal': count + 1, 'thread': thread(state), 'proof': 'direction' if direction else 'sole',
                'closed': await self.close()}

    # --- leaving the page as a person would ----------------------------------------------------------------------------
    async def close(self):
        """Close every open bubble by its own close control. True when none is left. Never raises. It never touches a
        composer: after a click on send whose fate is unknown, this is all that may be done."""
        try:
            for _ in range(4):
                button = await self.pick('close')
                if button is None:
                    break
                await button.click(timeout=TIMEOUT)
                await self.tab.wait_for_timeout(400)
            return not (await self.tab.evaluate(LOOK, self.args()))['boxes']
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
