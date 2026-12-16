"""Conservative page stops shared by both engines. Patterns are ASSUMED, not observed ATS markup."""
import re
from team_backend.formularios_empleo import Tree
from .contrato import Stop

# ASSUMED visible wall/field wording in English and Spanish; uncertain forms stop for manual review.
WALL=re.compile(r'create (?:an? |your )?account|sign (?:in|up)|log[ -]?in|crear (?:una )?cuenta|iniciar sesi[oó]n|'
                r'assessment|take (?:a |the )?test|prueba (?:t[eé]cnica|psicom[eé]trica)|'
                r'payment|credit card|tarjeta de cr[eé]dito|bank account|cuenta bancaria|routing number|'
                r'social security|government.?id|passport|pasaporte|c[eé]dula|national.?id|identificaci[oó]n oficial',re.I)


# A human check (ASSUMED wording and frame sources of reCAPTCHA, hCaptcha and Turnstile). It is never solved here:
# the form can be read and filled, and the member passes the check and sends, in the remote view (vista.py).
CAPTCHA=re.compile(r'captcha|verify (?:you are|you.re) human|turnstile|security challenge|challenges\.cloudflare\.com',re.I)


def check(html):
    """Stops on a wall; returns whether the page carries a human check."""
    tree=Tree();tree.feed(html);captcha=False
    for node in tree.root.walk():
        if node.tag in ('script','style'):
            # OBSERVED 2026-12-15 (Greenhouse): reCAPTCHA Enterprise is a script, with no frame until it runs.
            captcha=captcha or node.tag=='script' and bool(CAPTCHA.search(node.attrs.get('src','')))
            continue
        if node.attrs.get('type')=='password':raise Stop('La página pide iniciar sesión o crear una cuenta.')
        visible=node.text() if node.tag in ('label','legend','h1','h2','h3','button','p','iframe') else ''
        value=' '.join([visible,node.attrs.get('aria-label',''),node.attrs.get('title',''),node.attrs.get('src','')])
        if WALL.search(value):raise Stop('La página pide cuenta, captcha, pago, evaluación o datos restringidos; requiere revisión manual.')
        captcha=captcha or bool(CAPTCHA.search(value))
    return captcha
