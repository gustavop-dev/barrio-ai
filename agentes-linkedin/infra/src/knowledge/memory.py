import re
import uuid
from psycopg.types.json import Jsonb
from .db import connect

# Whose fact (organizaciones, phase 4; team_backend/hechos.py): a key of before ('trayectoria.inicio', the first member's
# and an installation's without members) has no prefix; a later member's starts with 'm:<member uuid>:' and her
# organization's (a fact the admin shared with every member) with 'o:<organization uuid>:'. Keys of before never carry
# ':' (preguntas.KEY), so the schema of the legacy table (its CHECK on namespace) stays as it is.
SCOPED=re.compile(r'^[mo]:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:')

def employment_key(key):
    """Employment answers never enter editorial prompts, including legacy rows marked public."""
    return SCOPED.sub('',key).startswith('empleo.')

def in_scope(key,scope):
    """Whether a stored key belongs to `scope`: None every key; '' the keys of before; else the keys with that prefix."""
    if scope is None:return True
    if scope=='':return not SCOPED.match(key)
    return key.startswith(scope)

def latest(confirmed_only=False,scope=None):
    """The latest version of each key. `scope` (hechos.scope): only that member's or organization's keys, without their
    prefix; None: every key, as stored."""
    with connect() as c:
        where="WHERE namespace='user' AND status='confirmed'" if confirmed_only else ''
        rows=c.execute('SELECT DISTINCT ON (namespace,key) * FROM memory '+where+' ORDER BY namespace,key,version DESC').fetchall()
    if scope is None:return rows
    return [dict(row,key=row['key'][len(scope):]) for row in rows if in_scope(row['key'],scope)]

def propose(namespace,key,value,author,evidence,expected_version=0,on_write=None):
    if namespace not in ('user','working') or not key.strip() or not evidence.strip():raise ValueError('Memoria requiere espacio, clave y procedencia')
    if employment_key(key):value=dict(value,uso_publico=False) if isinstance(value,dict) else {'texto':str(value),'uso_publico':False}
    with connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(103504)')
        version=c.execute('SELECT coalesce(max(version),0) AS v FROM memory WHERE namespace=%s AND key=%s',(namespace,key)).fetchone()['v']
        if version!=expected_version:raise ValueError('Conflicto de versión; volver a leer la memoria')
        mid=str(uuid.uuid4())
        c.execute('INSERT INTO memory(id,namespace,key,version,value,status,author,evidence) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(mid,namespace,key,version+1,Jsonb(value),'proposed',author,evidence))
        result={'id':mid,'version':version+1,'status':'proposed'}
        if on_write:on_write(c,result)
    return result

def confirm(mid,expected_version,on_write=None):
    """Only exposed on an authenticated human endpoint, never as an agent tool."""
    with connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(103504)')
        row=c.execute('SELECT * FROM memory WHERE id=%s',(mid,)).fetchone()
        if not row or row['namespace']!='user':raise ValueError('Solo hechos del usuario pueden confirmarse')
        version=c.execute('SELECT max(version) AS v FROM memory WHERE namespace=%s AND key=%s',(row['namespace'],row['key'])).fetchone()['v']
        if row['version']!=expected_version or version!=expected_version:raise ValueError('Versión desactualizada')
        if row['status']=='confirmed':
            result={'id':str(row['id']),'version':version,'status':'confirmed'}
            if on_write:on_write(c,result)
            return result
        new_id=str(uuid.uuid4())
        c.execute('INSERT INTO memory(id,namespace,key,version,value,status,author,evidence) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(new_id,row['namespace'],row['key'],version+1,Jsonb(row['value']),'confirmed','user',row['evidence']))
        result={'id':new_id,'version':version+1,'status':'confirmed'}
        if on_write:on_write(c,result)
    return result

def publishable(value):
    return isinstance(value,dict) and value.get('uso_publico') is True

def retired(value):
    """A confirmed tombstone ({'retirado': true}) withdraws a fact without deleting its history."""
    return isinstance(value,dict) and value.get('retirado') is True

def current_version(namespace,key):
    with connect() as c:
        return c.execute('SELECT coalesce(max(version),0) AS v FROM memory WHERE namespace=%s AND key=%s',(namespace,key)).fetchone()['v']

def confirmed_history(namespace,key):
    """Confirmed versions of one key, newest first."""
    with connect() as c:
        return c.execute("SELECT version,value,created_at FROM memory WHERE namespace=%s AND key=%s AND status='confirmed' ORDER BY version DESC",
                         (namespace,key)).fetchall()

def set_fact(key,value,author,evidence,on_write=None):
    """Human-only: propose and confirm a user fact in one step (an answer, a correction or a withdrawal)."""
    proposed=propose('user',key,value,author,evidence,expected_version=current_version('user',key))
    return confirm(proposed['id'],proposed['version'],on_write=on_write)

def confirmed_blocks(scope=None):
    """Confirmed user facts split by `uso_publico`. Only a dict value with uso_publico=true may be
    attributed to the user in public text; anything else is private guidance (the safe default).
    `scope`: only one member's (or organization's) facts (latest)."""
    public,private=[],[]
    for row in latest(True,scope):
        value=row['value'];base={'key':row['key'],'version':row['version']}
        if retired(value) or employment_key(row['key']):continue
        if publishable(value):
            fact=value['texto'] if isinstance(value.get('texto'),str) else {k:v for k,v in value.items() if k!='uso_publico'}
            public.append(dict(base,fact=fact))
        else:private.append(dict(base,guidance=value))
    return public,private
