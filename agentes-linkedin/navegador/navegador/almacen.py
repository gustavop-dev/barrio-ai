"""What the service keeps per account on disk, under <datos>/cuentas/<cuenta>/ (the data volume), so that a restart
forgets nothing that guards LinkedIn:

- perfil/        the Chromium profile. The LinkedIn session lives here and never leaves it.
- perfil-en-uso.lock  flock'd while a browser of ours has the profile open (pagina.hold), seen from other containers.
- detenida.json  present = the account is stopped (LinkedIn pushed back). Only an operator removes it (`reanudar`), or
                 a login from the app when the stop was the session going away (`sesion`, conexion.py).
- consumo.json   when each call left, over the last 24 h, per budget ('read', 'write' and each kind of write): the
                 budgets count from it.
- salida.json    the internet exit the session last went out by: a label (ajustes.Egress.label), never an address or
                 a credential. A different one is refused until an operator accepts it (`salida <cuenta> --aceptar`).
- salida-rechazada.json  since when that refusal lasts (only a time): the backend tells the owner once per episode. Gone
                 once the account opens by its exit again or an operator accepts the new one.
- postulaciones/ permanent per-job submit attempts, including uncertain ones; never pruned or reset with budgets.
- mensajes/      permanent send attempts of private messages, including uncertain ones: per member and ordinal, and
                 per member and text (the member and the text as hashes, never a name, an id or a text), each under
                 every key the member is known by; when the last one left (ultimo.json); and how many sends in a row
                 ended without proof (fallos.json: two latch the account's message sending off until an operator
                 releases it, `mensajes <cuenta> --reanudar`). Never pruned or reset with budgets.
- escrituras/    one file per write's request_id: LinkedIn's answer, or `sending` while it is out (and forever if the
                 process died mid-send). A repeated id gets the stored answer back, never a second send.

Files are replaced atomically (temp file + rename) and only the service's user can read them."""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

DAY = 86400
IMPORTED = 'otro-equipo'  # the egress of a profile copied from another machine: unknown, so never this one
KEEP_WRITES = 7 * DAY
KEEP_TEXT = 256 * 1024  # a stored answer longer than this is cut: enough for any write's answer


def write_json(path, data, sync=False):
    """`sync`: on disk before returning (the file, then its folder), for a record that must outlive a power cut."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump(data, handle, ensure_ascii=False)
        if sync:
            handle.flush()
            os.fsync(handle.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    if sync:
        try:
            folder = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(folder)
            finally:
                os.close(folder)
        except OSError:
            pass  # a filesystem that cannot sync a folder: the file itself was synced


def read_json(path):
    try:
        return json.loads(Path(path).read_text('utf-8'))
    except FileNotFoundError:
        return None
    except (ValueError, OSError):
        return {}  # unreadable: present but empty, so a stop flag still stops


def stamp(now):
    return datetime.fromtimestamp(now, tz=timezone.utc).isoformat(timespec='seconds')


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.profile = self.root / 'perfil'
        self._usage = None

    def exists(self):
        return self.profile.is_dir()

    # --- the stop flag: read from disk every time, so an operator's `reanudar` counts at once ----------------------
    def stopped(self):
        data = read_json(self.root / 'detenida.json')
        if data is None:
            return None
        return data if isinstance(data, dict) and data else {'motivo': 'archivo de parada ilegible', 'desde': ''}

    def stop(self, reason, now=None, session=False):
        """`session`: the stop was the session going away (a login or checkpoint page, the cookie gone), which a new
        login in this browser mends; any other pushback waits for an operator."""
        if not self.stopped():
            write_json(self.root / 'detenida.json', {'motivo': str(reason)[:300], 'desde': stamp(now or time.time()),
                                                     **({'sesion': True} if session else {})})

    def resume(self):
        """Clear the stop; returns what it said, or None when the account was not stopped."""
        was = self.stopped()
        (self.root / 'detenida.json').unlink(missing_ok=True)
        return was

    # --- budgets: the moments calls left, per budget ('read', 'write', or a kind of write such as 'comment') ---------
    def usage(self, kind, now):
        if self._usage is None:
            data = read_json(self.root / 'consumo.json')
            data = data if isinstance(data, dict) else {}
            self._usage = {k: [t for t in v if isinstance(t, (int, float))] for k, v in data.items() if isinstance(v, list)}
        self._usage[kind] = [t for t in self._usage.get(kind) or [] if now - t < DAY]
        return list(self._usage[kind])

    def count(self, kinds, now):
        """One call left now: it counts in each of `kinds` (a write in 'write' and in its own kind), in one file write."""
        for kind in (kinds,) if isinstance(kinds, str) else kinds:
            self.usage(kind, now)
            self._usage[kind].append(now)
        write_json(self.root / 'consumo.json', self._usage)

    # --- the internet exit: a session that hops between IPs is LinkedIn's first reason to end it ----------------------
    def egress(self):
        """The label the account last went out by; None when it never went out from here; '?' when unreadable."""
        data = read_json(self.root / 'salida.json')
        if data is None:
            return None
        return data['salida'] if isinstance(data, dict) and isinstance(data.get('salida'), str) else '?'

    def set_egress(self, label, now=None):
        write_json(self.root / 'salida.json', {'salida': str(label), 'desde': stamp(now or time.time())})
        self.egress_matches()

    def egress_refused(self, now):
        """When the refusal of another exit began: kept from the first refused call, so every refusal of one episode
        carries the same moment and the backend says it once."""
        data = read_json(self.root / 'salida-rechazada.json')
        if isinstance(data, dict) and isinstance(data.get('desde'), str) and data['desde']:
            return data['desde']
        since = stamp(now)
        write_json(self.root / 'salida-rechazada.json', {'desde': since})
        return since

    def egress_matches(self):
        """The episode is over: the configured exit is the session's again (accepted, or put back)."""
        (self.root / 'salida-rechazada.json').unlink(missing_ok=True)

    # --- writes by request_id ----------------------------------------------------------------------------------------
    def _write_path(self, request_id):
        return self.root / 'escrituras' / f'{request_id}.json'

    def write_record(self, request_id):
        """{'state': 'sending'|'answered', 'answer': {...}} of a write already sent with this id, or None."""
        data = read_json(self._write_path(request_id))
        if data is None:
            return None
        return data if isinstance(data, dict) and data.get('state') else {'state': 'sending'}

    def sending(self, request_id, now):
        write_json(self._write_path(request_id), {'state': 'sending', 'at': now})

    def answered(self, request_id, answer, now):
        kept = {**answer, 'text': (answer.get('text') or '')[:KEEP_TEXT]}
        write_json(self._write_path(request_id), {'state': 'answered', 'at': now, 'answer': kept})

    def prune_writes(self, now):
        folder = self.root / 'escrituras'
        for path in folder.glob('*.json') if folder.is_dir() else ():
            try:
                if now - path.stat().st_mtime > KEEP_WRITES:
                    path.unlink()
            except OSError:
                pass

    def application_attempt(self,path):
        # The allowlist proved the job id is digits. These tombstones are never pruned or reset with budgets.
        target=self.root / 'postulaciones' / (path.strip('/').split('/')[-1]+'.json')
        if not target.exists():return None
        record=read_json(target)
        return record if isinstance(record,dict) and record else {'uncertain':True}

    def attempt_application(self,path,request_id,now):
        write_json(self.root / 'postulaciones' / (path.strip('/').split('/')[-1]+'.json'),
                   {'request_id':request_id,'at':now})

    # --- private messages: permanent records per member, by ordinal (her 1st, 2nd... message from the account) and by
    # text. `members` are mensajes.Conversation.keys: one hash per identifier she is known by (the one asked, the
    # address her profile landed on); a record under any of them counts, and a new one is written under all.
    MESSAGE_LATCH = 2  # sends in a row that ended after the click without proof

    def _message_path(self, member, mark):
        return self.root / 'mensajes' / f'{member}-{mark}.json'

    def _message_record(self, members, mark):
        for member in members:
            target = self._message_path(member, mark)
            if target.exists():
                record = read_json(target)
                return record if isinstance(record, dict) and record else {'state': 'sending'}
        return None

    def message_attempt(self, members, ordinal):
        """The record of an attempt to send that message ({'state': 'sending'|'sent', ...}), or None. An unreadable
        one counts as an attempt whose fate is unknown."""
        return self._message_record(members, int(ordinal))

    def message_said(self, members, text):
        """The record of an attempt to send that text (mensajes.text_key: a hash) to that member, or None."""
        return self._message_record(members, f't-{text}')

    def _mark_message(self, members, ordinal, text, record):
        for member in members:
            write_json(self._message_path(member, int(ordinal)), record, sync=True)
            write_json(self._message_path(member, f't-{text}'), record, sync=True)

    def attempt_message(self, members, ordinal, text, request_id, now):
        """Written at the click boundary, synced to disk: from here the message may have left, and neither that place
        in her thread nor that text is ever sent to her again."""
        self._mark_message(members, ordinal, text, {'state': 'sending', 'request_id': request_id, 'at': now})
        write_json(self.root / 'mensajes' / 'ultimo.json', {'members': list(members), 'at': now}, sync=True)

    def message_sent(self, members, ordinal, text, request_id, now):
        """The message was seen in the thread after sending."""
        self._mark_message(members, ordinal, text, {'state': 'sent', 'request_id': request_id, 'at': now})

    def message_failures(self):
        """How many sends in a row ended after the click without proof. An unreadable count is the latch's own."""
        data = read_json(self.root / 'mensajes' / 'fallos.json')
        if data is None:
            return 0
        count = data.get('count') if isinstance(data, dict) else None
        return count if type(count) is int and count >= 0 else self.MESSAGE_LATCH

    def message_latched(self):
        return self.message_failures() >= self.MESSAGE_LATCH

    def message_failed(self, now):
        """One more send whose click left no proof. Returns whether message sending is latched off from now."""
        count = self.message_failures() + 1
        write_json(self.root / 'mensajes' / 'fallos.json', {'count': count, 'at': now}, sync=True)
        return count >= self.MESSAGE_LATCH

    def message_proved(self):
        """A send left its proof: the count of failures in a row starts again."""
        (self.root / 'mensajes' / 'fallos.json').unlink(missing_ok=True)

    def release_messages(self):
        """An operator looked: message sending may go on. Returns whether there was anything to release."""
        had = self.message_failures() > 0
        self.message_proved()
        return had

    def last_message(self):
        """{'members', 'at'} of the last attempt to send a private message, or None: the spacing counts from it."""
        path = self.root / 'mensajes' / 'ultimo.json'
        data = read_json(path)
        if data is None:
            return None
        if isinstance(data, dict) and isinstance(data.get('at'), (int, float)) and not isinstance(data['at'], bool):
            return data
        try:  # unreadable: someone was written to, so the spacing counts from the file's own time
            return {'members': [], 'at': path.stat().st_mtime}
        except OSError:
            return {'members': [], 'at': time.time()}
