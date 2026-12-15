"""Conservative page stops shared by both engines. Patterns are ASSUMED, not observed ATS markup."""
import re
from team_backend.formularios_empleo import Tree
from .contrato import Stop

# ASSUMED visible wall/field wording in English and Spanish; uncertain forms stop for manual review.
WALL=re.compile(r'create (?:an? |your )?account|sign (?:in|up)|log[ -]?in|crear (?:una )?cuenta|iniciar sesi[oó]n|'
                r'captcha|verify (?:you are|you.re) human|assessment|take (?:a |the )?test|prueba (?:t[eé]cnica|psicom[eé]trica)|'
                r'payment|credit card|tarjeta de cr[eé]dito|bank account|cuenta bancaria|routing number|'
                r'social security|government.?id|passport|pasaporte|c[eé]dula|national.?id|identificaci[oó]n oficial',re.I)


def check(html):
    tree=Tree();tree.feed(html)
    for node in tree.root.walk():
        if node.tag in ('script','style'):continue
        if node.attrs.get('type')=='password':raise Stop('La página pide iniciar sesión o crear una cuenta.')
        visible=node.text() if node.tag in ('label','legend','h1','h2','h3','button','p','iframe') else ''
        value=' '.join([visible,node.attrs.get('aria-label',''),node.attrs.get('title',''),node.attrs.get('src','')])
        if WALL.search(value):raise Stop('La página pide cuenta, captcha, pago, evaluación o datos restringidos; requiere revisión manual.')
