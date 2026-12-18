"""Deterministic content guards shared by the autonomous gates (comments INT-03 and own posts CONT-09).

Confirmed user memory carries `uso_publico` (knowledge.memory.confirmed_blocks): public facts may be
attributed to Gustavo; private guidance (priorities, audience segment, cadence, limits) only orients
decisions and must never appear or be paraphrased in public text. These checks back up the model
reviewer: they are narrow on purpose and block on the safe side."""
import json
import re
import unicodedata

# Private orientation from the internal brief (docs/brief-gustavo-posicionamiento.md, 2026-11-06). The editorial
# circuit adds it to the confirmed private memory so the director can use it and the verifier can catch leaks.
BASELINE_GUIDANCE=[
    {'key':'brief.prioridad','guidance':'Prioridad estratégica 60% oportunidades personales en startups / 40% contratos de '
     'ProjectApp. Orienta la elección de temas y modalidades; no es una cuota de posts ni se menciona.'},
    {'key':'brief.audiencia','guidance':'Foco inicial: founders de startups en EE. UU. con ronda semilla o posterior, o con clientes '
     'que pagan (Gustavo, 12/11/2026), con afinidad hispanohablante declarada y abierta a otros founders. Nunca se publica el segmento.'},
    {'key':'brief.limites','guidance':'Sin humo, sin temas que Gustavo no domina, sin experiencias, cifras ni clientes inventados. '
     'Remuneraciones, bandas salariales, LLC, cobros y la futura incorporación a Beloz nunca se publican.'},
]
PRIVATE=re.compile(r'\b60\s*/\s*40\b|\b60\s*%[^.\n]{0,80}\b40\s*%|\b40\s*%[^.\n]{0,80}\b60\s*%|hispanohablante|'
                   r'(?:spanish[- ]speaking|hispanic|latin[oa]s?|latinx|latam|latin[- ]american)\s+(?:founders?|ceos?|entrepreneurs?|startups?)|'
                   r'\$?\s?5[,.]?000\s*(?:-|–|to)\s*\$?\s?7[,.]?999|\bLLC\b|\bbeloz\b',re.I)
# First-person lived experience; with no public facts confirmed it cannot be attributed to Gustavo. Spanish
# forms matter because comments follow the language of the post and Gustavo's voice tells stories in first person.
EXPERIENCE=re.compile(r"\b(?:I|we)(?:'ve| have)?\s+(?:built|shipped|led|launched|delivered|migrated|scaled|grew|founded|hired|"
                      r"cut|reduced|increased|deployed|rebuilt|rewrote|implemented|designed|managed|closed|raised)\b|"
                      r"\b(?:my|our)\s+(?:clients?|customers?|team|startup|company|agency|project|projects|product)\b|"
                      r"\b(?:last|this)\s+(?:year|month|week|quarter)\s+(?:I|we)\b|"
                      r"\b(?:constru[ií]|lanc[ée]|lider[ée]|implement[ée]|dise[ñn][ée]|migr[ée]|escal[ée]|fund[ée]|contrat[ée]|"
                      r"desplegu[ée]|reescrib[ií]|entregu[ée]|constru[ií]mos|lanzamos|lideramos|implementamos|dise[ñn]amos|"
                      r"migramos|escalamos|fundamos|contratamos|desplegamos|reescribimos|entregamos)\b|"
                      r"\b(?:mis|mi|nuestr[oa]s?)\s+(?:clientes?|equipo|startup|empresa|agencia|proyectos?|producto)\b",re.I)

def blocks(member=None):
    """(public_facts, private_guidance) of one member (organizaciones, phase 4): her confirmed memory and her organization's
    company facts (hechos.confirmed_blocks), the brief's private orientation when she is the installation's first person
    (BASELINE_GUIDANCE is Gustavo's brief) and her current orientation, so the leak checks also protect what she tells the
    team. Never another member's. `member=None`: the default member (MiembroRequerido among several active ones)."""
    from . import hechos, miembros
    from .orientacion import text
    member=miembros.resolve(member)
    public,private=hechos.confirmed_blocks(member)
    current=text(member)
    baseline=BASELINE_GUIDANCE if miembros.is_first(member) else []
    return public,private+baseline+([{'key':'orientacion','guidance':current}] if current else [])

def text_checks(text,member=None,experience=True,own=()):
    """private_leaks and invented_experience of a text written in one member's name, against HER blocks and naming her
    (organizaciones, phase 4): never another member's facts or guidance. `member=None`: the default member's blocks
    (MiembroRequerido among several active ones) and the name of always (OWNER): a check that is not told whose text it
    is reads no identity. experience='figures': only invented_figures (the post's final gate, 19/11/2026). `own`: her
    own words in the capture «para un post» this text was written from (own_text): a backing next to her facts, and a
    sentence of hers that also sits in her private memory is not a leak there (private_leaks)."""
    public,private=blocks(member)
    if member is None:
        name=OWNER
    else:
        from . import identidad
        name=identidad.of(member).name
    reasons=private_leaks(text,private,name,own)
    if experience=='figures':return reasons+invented_figures(text,public,name,own)
    return reasons+invented_experience(text,public,name,own) if experience else reasons

def _words(value):
    raw=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)
    return re.findall(r'[a-z0-9áéíóúñü]+',raw.lower())

def _shingles(value,n=6):
    words=_words(value)
    return {' '.join(words[i:i+n]) for i in range(len(words)-n+1)}

OWNER='Gustavo'  # the name the reasons used before organizations; callers pass the member's (identidad.of(...).name)

def private_leaks(text,private_guidance=(),name=OWNER,own=()):
    """Reasons why `text` would expose private guidance; empty when it does not. `name`: whose guidance, for the reason.
    `own`: his own words in the capture «para un post» the text was written from (own_text). Six words in a row that he
    wrote there himself are his to publish in that piece even when a private note of his says the same (17/12/2026), so
    they are not compared; any other run of his private memory still is, and the fixed patterns (PRIVATE: priorities,
    segment, conditions) stop the text whatever his capture says."""
    reasons=[]
    if PRIVATE.search(text or ''):reasons.append(f'Deja traslucir orientación privada de {name} (prioridades, segmento o condiciones)')
    shingles=_shingles(text or '')
    own=own_text(own)
    if own:shingles-=_shingles(own)
    for item in private_guidance:
        if shingles & _shingles(item.get('guidance','')):
            reasons.append(f'Reproduce orientación privada ({item.get("key")})');break
    return reasons

# Comparing a claim with the facts: words that carry no evidence (function words in English and Spanish, time words and
# the experience verbs themselves: a fact that says «built» does not support every «I built»).
STOP=frozenset('''a about after again ago all also an and any are as at back be because been before but by can could did do does
done each even every first for from had has have he her here him his how i if in into is it its just last like lot made make many
me more most much my no not of off on one only or other our out over really same she should since so some still such than that the
their them then there these they thing things this those three time times to two under up us very was way we were what when where
which while who why will with would year years month months week weeks quarter day days you your
al algo algun alguna alguno anos ano aqui asi cada como con cuando de del desde donde el ella ellos en entre era es esa ese eso esta
estas este esto estos fue habia hace hasta hizo la las le les lo los mas me mes meses mi mis muy nos nosotros nuestra nuestras
nuestro nuestros o otra otro para pasado pasada pero por porque que se semana semanas ser si sin sobre son su sus tambien tiene todo
todos toda todas tu un una uno unos unas ya yo
built shipped led launched delivered migrated scaled grew founded hired cut reduced increased deployed rebuilt rewrote implemented
designed managed closed raised ve construi lance lidere implemente disene migre escale funde contrate desplegue reescribi entregue
construimos lanzamos lideramos implementamos disenamos migramos escalamos fundamos contratamos desplegamos reescribimos
entregamos'''.split())
# Bilingual families, so a fact written in Spanish supports a claim in English and vice versa. Having a team, a company
# or clients is one family: any confirmed organisation of Gustavo supports «my team», «our clients» or «mi empresa».
FAMILY={**dict.fromkeys('''team equipo company companie empresa agency agencie agencia studio estudio startup founder fundador fundadora
cofounder client cliente customer'''.split(),'organizacion'),
        **dict.fromkeys('product producto project proyecto'.split(),'producto'),'ai':'ia'}
NUMBER=re.compile(r'\d+(?:[.,]\d+)*')
SENTENCE=re.compile(r'(?<=[.!?])\s+|\n+')
MAX_CLAIMS=3
# A sentence that asks, imagines or reports what a source says narrates no lived experience, whatever its wording
# (19/11/2026: «if we built…», «imagine my team…» or «last year I read that a study…» were flagged as invented).
NOT_LIVED=re.compile(r"\b(?:if|imagine|suppose|according to|(?:a|the|one|this|that|new|recent) (?:report|study|survey)|"
                     r"studies|research (?:shows|suggests|found|finds)|si|imagina|supongamos|según|"
                     r"(?:un|el|este|ese) (?:informe|estudio)|una encuesta)\b",re.I)
YEAR=re.compile(r'(?:19|20)\d\d')  # a year is a date, not a figure about his work

def _plain(value):
    raw=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)
    return ''.join(c for c in unicodedata.normalize('NFKD',raw.lower()) if not unicodedata.combining(c))

def _evidence(value):
    """Content words of a text, accent-free, plural-folded and mapped to their bilingual family."""
    words=set()
    for word in re.findall(r'[a-z][a-z0-9]+',_plain(value)):
        word=word[:-1] if len(word)>4 and word.endswith('s') else word
        if word not in STOP:words.add(FAMILY.get(word,word))
    return words

def _numbers(value):
    return {re.sub(r'[.,]','',n) for n in NUMBER.findall(value if isinstance(value,str) else json.dumps(value,ensure_ascii=False))}

def _fact_text(fact):
    """A public fact as text: its value and the words of its memory key (e.g. trayectoria.projectapp)."""
    if not isinstance(fact,dict):return _plain(fact)
    return ' '.join([str(fact.get('key','')).replace('.',' ').replace('_',' '),_plain(fact.get('fact',''))])

# What Gustavo tells about himself in his own capture «para un post» is a fact he authorized for the piece that uses it
# (17/12/2026: «lo que yo mismo decidí compartir»). The guards take those words as one more backing, per piece: they are
# never memory. A voice note says some numbers in words: 2 to 20 and the tens up to 90, in Spanish and English, count as
# the figure a post would write. Left out on purpose, because the word is common with another meaning: «ten» (Spanish
# «ten cuidado») and «once» (English «once»), so 10 is only «diez» and 11 only «eleven»; and «cien», «mil», «hundred»
# and «thousand» («mil gracias», «a hundred times»): those figures back a text only when he wrote them in digits.
SPOKEN={w:str(n) for n,names in enumerate(('dos two','tres three','cuatro four','cinco five','seis six','siete seven','ocho eight',
    'nueve nine','diez','eleven','doce twelve','trece thirteen','catorce fourteen','quince fifteen','dieciseis sixteen',
    'diecisiete seventeen','dieciocho eighteen','diecinueve nineteen','veinte twenty'),2) for w in names.split()}
SPOKEN.update({w:n for n,names in (('30','treinta thirty'),('40','cuarenta forty'),('50','cincuenta fifty'),('60','sesenta sixty'),
    ('70','setenta seventy'),('80','ochenta eighty'),('90','noventa ninety')) for w in names.split()})

def own_text(own):
    """Her own words as one text: a string, or the piece's owner_captures ([{id, text}]). Empty without any."""
    if isinstance(own,str):return own.strip()
    return ' '.join(str(item.get('text') if isinstance(item,dict) else item or '').strip() for item in own or []).strip()

def _spoken(text):
    return {SPOKEN[w] for w in re.findall(r'[a-z]+',_plain(text)) if w in SPOKEN}

def _in_post(sentence,post):
    """Whether a flagged sentence is one of the verified post, word for word: a whole first-person sentence of `post`
    inside it, with no other experience wording around it (an image's line copied from the post it illustrates)."""
    for line in SENTENCE.split(post or ''):
        line=line.strip().rstrip('.!?…')  # a card may drop the closing mark
        if line and EXPERIENCE.search(line) and line in sentence and not EXPERIENCE.search(sentence.replace(line,' ')):return True
    return False

def experience_claims(text):
    """First-person experience claims: (sentence, trigger) for each sentence that attributes lived experience. A question,
    a hypothesis or a sentence about what a source reports is skipped (NOT_LIVED)."""
    claims=[]
    for sentence in SENTENCE.split(text or ''):
        sentence=sentence.strip()
        if not sentence or sentence.rstrip('"\'”’»)').endswith('?') or NOT_LIVED.search(sentence):continue
        match=EXPERIENCE.search(sentence)
        if match:claims.append((sentence,match.group(0)))
    return claims

def invented_experience(text,public_facts,name=OWNER,own=(),post=''):
    """Reasons why `text` attributes experience to Gustavo that his confirmed public facts do not support.
    With no public facts, any first-person experience is invented. With facts, each claim (the sentence around the
    trigger) is compared with them and flagged only when nothing backs it: a number about his work that no fact
    contains, or neither a content word nor a number in common with any fact. Narrow on purpose (one shared word is
    enough, and having a team, company or clients counts as one family): the verifier stays the main judge.
    `own`: his own words in the capture «para un post» the text was written from (own_text), added to the facts for
    that text only. They back a claim as loosely as a fact does (one shared content word or number, often none across
    Spanish and English), so this neither proves a claim is his nor catches every addition: the verifier judges that,
    with the same words in hand. What is passed as `own` is the caller's choice (capturas.own_words: his note and
    transcript only); this function cannot tell his words from anyone else's.
    `post`: the piece's verified final text, for the texts of its image: a sentence copied from it word for word was
    already judged there and is not flagged again."""
    claims=[c for c in experience_claims(text) if not _in_post(c[0],post)] if post else experience_claims(text);own=own_text(own)
    if not public_facts and not own:
        return [f'Atribuye experiencia a {name} sin hechos públicos confirmados («{trigger}»)' for _,trigger in claims[:MAX_CLAIMS]]
    facts=' '.join([_fact_text(f) for f in public_facts or []]+([_plain(own)] if own else []))
    known_words,known_numbers=_evidence(facts),_numbers(facts)|_spoken(own)
    reasons=[]
    for sentence,trigger in claims:
        quote=sentence if len(sentence)<=160 else sentence[:157]+'...'
        numbers=_numbers(sentence);figures=sorted(n for n in numbers-known_numbers if not YEAR.fullmatch(n))
        if figures:reasons.append(f'Cifra sobre el trabajo de {name} que no consta en sus hechos públicos («{figures[0]}» en «{quote}»)')
        elif not (_evidence(sentence)&known_words or numbers&known_numbers):
            reasons.append(f'Atribuye a {name} una experiencia que no consta en sus hechos públicos («{quote}»)')
        if len(reasons)>=MAX_CLAIMS:break
    return reasons


def invented_figures(text,public_facts,name=OWNER,own=()):
    """The concrete, checkable part of an invented experience: a figure (not a year) in a first-person experience
    sentence that no public fact contains («we cut their costs 40%», «I closed 12 clients»). The post's deterministic
    rule since 19/11/2026: the wording alone (invented_experience) only points sentences out to the verifier, because it
    fired on opinions and general claims; a number about his work is a fact, and an invented one is never published.
    `own`: a figure he said himself in the capture «para un post» the text comes from is his, not invented."""
    own=own_text(own);known=_numbers(' '.join(_fact_text(f) for f in public_facts or []))|_numbers(own)|_spoken(own);reasons=[]
    for sentence,_ in experience_claims(text):
        figures=sorted(n for n in _numbers(sentence)-known if not YEAR.fullmatch(n))
        if figures:
            quote=sentence if len(sentence)<=160 else sentence[:157]+'...'
            reasons.append(f'Cifra sobre el trabajo de {name} que no consta en sus hechos públicos («{figures[0]}» en «{quote}»)')
        if len(reasons)>=MAX_CLAIMS:break
    return reasons
