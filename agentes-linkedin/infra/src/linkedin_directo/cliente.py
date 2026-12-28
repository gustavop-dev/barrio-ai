"""The 30 operations Barrio asks of LinkedIn, made directly (ported from spikes/linkedin-directo/directo.py), with the
arguments and answers of the backend's connector (team_backend.connectors_directo.DirectoConnector), plus `analytics`
(the account's own creator analytics, analitica.py).

Every call goes through `_send`: the allowlist first (permitidas.check), then the Transport, then check_answer. Some
operations need more than one call (shown per method); a write never makes a read after sending, so a failure after
the write can never be mistaken for one before it. Reads that need the account's own ids (/me) make it once per
client. Ids are described in lectura.py and docs/navegador-contrato.md."""
import json
import re
from datetime import date, datetime
from urllib.parse import quote

from . import analitica, lectura, permitidas, rutas
from .errores import LinkedInError, NoteQuota
from .transporte import Request, check_answer

# LinkedIn error codes that prove an invitation was refused for its note alone and none was created. None has been
# seen yet: until one is captured, every rejected invitation stays a plain error (a note quota needs proof).
NOTE_QUOTA_CODES = frozenset()
PROFILE_ID = re.compile(r'ACo[A-Za-z0-9_\-]{10,100}')
IDENTITY = re.compile(r'[A-Za-z0-9][A-Za-z0-9\-_%.]{1,99}')
QUERY_ID = re.compile(r'[A-Za-z][A-Za-z0-9_]{1,100}\.[0-9a-f]{16,64}')
PARSE_ERRORS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def invalid(what):
    return LinkedInError(f'{what} inválido; no se envió nada.', kind='invalid')


def activity_id(post_id):
    found = rutas.ACTIVITY.fullmatch(str(post_id or ''))
    if not found:
        raise invalid('Identificador de publicación')
    return found.group(1)


def comment_id(value):
    if not rutas.COMMENT_ID.fullmatch(str(value or '')):
        raise invalid('Identificador de comentario')
    return str(value)


def reaction_type(reaction):
    if reaction not in rutas.REACTIONS:
        raise LinkedInError('Reacción no admitida.', kind='invalid')
    return rutas.REACTIONS[reaction]


class Cliente:
    # The one window profile_views answers (LinkedIn's summary card): callers ask for this one (team_backend/metricas).
    profile_views_days = rutas.VIEWS_DAYS

    def __init__(self, transport):
        self.t = transport
        self.me = {}  # public_id, fsd and member of the account, from /me
        self.members = {}  # profile id -> member id, from every read that shows both: follow needs the member id
        self.secrets = {}  # received invitation id -> its shared secret: accepting needs it
        self.geo = None  # the location typeahead request, kept per client (two calls to get it)

    # --- calls -------------------------------------------------------------------------------------------------------
    def _send(self, request):
        permitidas.check(request)
        return check_answer(request, self.t.send(request))

    def _get(self, path, params=None, operation=''):
        return self._send(Request('GET', rutas.voyager(path, params), 'voyager', operation=operation))

    def _page(self, path, operation):
        return rutas.unescape(self._send(Request('GET', path, 'page', operation=operation)))

    @staticmethod
    def _draft(request, operation, states=(), screen=None):
        """The Request of a server-driven UI write, built and not sent (the canary checks it against the allowlist)."""
        body = rutas.envelope(request, states, screen)
        return Request('POST', rutas.sdui(request['requestId']), 'sdui', body, True, operation)

    def _sent(self, write):
        """Send a write built by _draft. Its answer is a component stream whose `errors` list says whether the server
        did it; a 2xx without the list is taken as done (the callers confirm every write by reading)."""
        stream = self._send(write)
        errors = lectura.stream_errors(stream)
        if errors:
            raise LinkedInError(f'LinkedIn rechazó {write.operation} ({len(errors)} errores).', kind='rejected')
        return stream

    def _write(self, request, operation, states=(), screen=None):
        """One server-driven UI write."""
        return self._sent(self._draft(request, operation, states, screen))

    def _graphql(self, prefixes, variables, fallback, host, operation):
        """A query id the page used itself, for a call with the same variable names, wins over the fixed one."""
        live = self.t.live_query(prefixes, list(variables)) or {}
        path = str(live.get('path') or '')
        path = path[len(rutas.VOYAGER):] if path.startswith(rutas.VOYAGER + '/') else path  # either form of the path
        if QUERY_ID.fullmatch(str(live.get('query_id') or '')) and re.fullmatch(r'/[A-Za-z0-9/_\-]{1,100}', path):
            host, query_id = path, live['query_id']
            variables = {k: v for k, v in variables.items() if k in (live.get('variables') or variables)}
        else:
            query_id = fallback
        return self._get(rutas.graphql(host, query_id, variables), operation=operation)

    def _read(self, parse, *args):
        """Parse an answer; a shape LinkedIn changed becomes a plain error, never a crash in the caller. Its detail
        names the parser and the Python error, never the answer."""
        try:
            return parse(*args)
        except PARSE_ERRORS as exc:
            raise LinkedInError('LinkedIn: respuesta con una forma inesperada.', kind='unreadable',
                                detail={'lectura': parse.__name__, 'error': type(exc).__name__}) from None

    def _own(self):
        if not self.me.get('fsd'):
            self.account_status()
        return self.me

    def _person(self, identifier, operation):
        ident = self._own()['public_id'] if identifier == 'me' else str(identifier or '')
        if not IDENTITY.fullmatch(ident):
            raise invalid('Identificador de perfil')
        answer = self._get('/identity/dash/profiles', {'q': 'memberIdentity', 'memberIdentity': ident,
                                                       'decorationId': rutas.PROFILE_DECO}, operation)
        found = self._read(lectura.person, answer, ident, self.members)
        if not found or not found['id']:
            raise LinkedInError('LinkedIn: perfil no encontrado.', kind='not_found', status=404)
        return found

    def _profile_id(self, user_id, operation):
        """The fsd_profile id the routes take: as given when it looks like one, else read once."""
        if user_id == 'me':
            return self._own()['fsd']
        return user_id if PROFILE_ID.fullmatch(str(user_id or '')) else self._person(user_id, operation)['id']

    # --- account and profiles ----------------------------------------------------------------------------------------
    def account_status(self):
        """/me: answering it means the session works (one call)."""
        me = self._read(lectura.own, self._get('/me', operation='account_status'))
        if not me.get('fsd') or not me.get('public_id'):
            raise LinkedInError('LinkedIn: /me sin el perfil de la cuenta.', kind='unreadable', detail={
                'lectura': 'own', 'faltan': [k for k in ('fsd', 'public_id') if not me.get(k)]})
        self.me = me
        if me.get('member'):
            self.members[me['fsd']] = me['member']
        return {'status': 'running', 'is_locked': False}

    def get_user(self, identifier):
        """Public id, profile id or 'me' (one call; /me once for 'me')."""
        found = self._person(identifier, 'get_user')
        return {k: found[k] for k in ('id', 'public_identifier', 'display_name', 'profile_url', 'headline', 'type')}

    def get_profile(self, user_id):
        """The profile and, from the top card, distance, a pending invitation, follow state and the person's reach
        (two calls; public client libraries note that the top card registers a profile view). The account's own
        profile skips the top card."""
        found = self._person(user_id, 'get_profile')
        out = {k: found[k] for k in ('id', 'public_identifier', 'display_name', 'profile_url', 'headline', 'type')}
        out.update(location=found['location'], network_distance='', is_following=False, relation_request_status='',
                   invitation_id='', is_restricted=False, signals={'bio': found['bio']} if found['bio'] else {})
        if user_id == 'me' or (self.me.get('fsd') and found['id'] == self.me['fsd']):
            out['network_distance'] = 'SELF'
            return out
        if not found['public_identifier']:
            return out
        card = self._get(rutas.top_card(found['public_identifier']), operation='get_profile')
        relation = self._read(lectura.relation, card, found['public_identifier'])
        signals = {k: relation[k] for k in ('followers', 'connections') if relation[k] is not None}
        out.update(network_distance=relation['network_distance'], is_following=relation['is_following'],
                   relation_request_status='PENDING' if relation['pending'] else '',
                   invitation_id=relation['invitation_id'], signals={**signals, **out['signals']})
        return out

    def own_audience(self):
        """Followers and connections from the account's own top card (/me once, then one call)."""
        me = self._own()
        card = self._get(rutas.top_card(me['public_id']), operation='own_audience')
        relation = self._read(lectura.relation, card, me['public_id'])
        return {'followers': relation['followers'], 'connections': relation['connections']}

    def analytics(self, start, end, order=None):
        """The account's creator analytics for [start, end] (UTC days, both included) as an analitica.Workbook (one
        call): the export dialog's answer already carries the whole workbook. Opening the dialog changes nothing.
        `order` ('dmy' or 'mdy') is the account's date order, needed only when the workbook's dates are ambiguous."""
        try:
            first, last = (d.date() if isinstance(d, datetime) else d if isinstance(d, date) else date.fromisoformat(str(d))
                           for d in (start, end))
        except ValueError:
            raise invalid('Rango de fechas') from None
        if first > last or (last - first).days + 1 > permitidas.ANALYTICS_DAYS:
            raise invalid('Rango de fechas')
        body = rutas.analytics_export(first.isoformat(), last.isoformat())
        stream = self._send(Request('POST', rutas.navigation(rutas.ANALYTICS_SCREEN), 'sdui', body,
                                    operation='analytics'))
        return analitica.read(stream, first, last, order)

    def profile_views(self, days=14):
        """LinkedIn's summary of profile views counts its own window (profile_views_days); any other window is not
        available and stays absent without calling."""
        if int(days) != self.profile_views_days:
            return None
        return self._read(lectura.profile_views, self._get('/identity/wvmpCards', operation='profile_views'))

    # --- posts and comments ------------------------------------------------------------------------------------------
    def list_user_posts(self, user_id, limit=10):
        """The old feed's member shares (one call; the profile read first only for a public id). For the account's
        own posts the counters carry the impressions."""
        fsd = self._profile_id(user_id, 'list_user_posts')
        answer = self._get('/identity/profileUpdatesV2', {
            'q': 'memberShareFeed', 'profileUrn': f'urn:li:fsd_profile:{fsd}', 'moduleKey': 'member-shares:phone',
            'count': int(limit), 'start': 0, 'includeLongTermHistory': 'true'}, 'list_user_posts')
        return self._read(lectura.posts, answer, fsd, self.members)[:int(limit)]

    def get_post(self, post_id):
        """One post (one call): the highlightedFeed finder answers the asked update first. Impressions come null."""
        aid = activity_id(post_id)
        urn = quote(f'urn:li:activity:{aid}', safe='')
        answer = self._get(f'/feed/updates?q=highlightedFeed&highlightedUpdateUrns=List({urn})', operation='get_post')
        found = self._read(lectura.highlighted, answer, aid, self.members)
        if not found:
            raise LinkedInError('LinkedIn: el primer resultado no es la publicación pedida.', kind='not_found', status=404)
        return found

    def list_comments(self, post_id, limit=50):
        """Top-level comments (one call, /me once to know which are the account's own)."""
        aid, own = activity_id(post_id), self._own()
        answer = self._get('/feed/comments', {'q': 'comments', 'updateId': f'activity:{aid}', 'count': int(limit),
                                              'start': 0, 'sortOrder': 'RELEVANCE'}, 'list_comments')
        return self._read(lectura.comments, answer, own['fsd'], None, self.members)[:int(limit)]

    def list_comment_thread(self, post_id, comment, limit=50):
        """The answers of one comment (one call): the same finder with the comment's thread, percent-encoded as a
        plain string (written raw, Rest.li reads it as a record and answers 400)."""
        aid, cid, own = activity_id(post_id), comment_id(comment), self._own()
        thread = quote(f'comment:(activity:{aid},{cid})', safe='')
        answer = self._get(f'/feed/comments?q=comments&updateId={thread}&count={int(limit)}&start=0'
                           f'&sortOrder=CHRONOLOGICAL', operation='list_comment_thread')
        return self._read(lectura.comments, answer, own['fsd'], cid, self.members)[:int(limit)]

    @staticmethod
    def _comment_template(page, aid, parent):
        """The post page carries one createComment request for its box and one per reply box it draws (its first few
        comments); a reply to a comment it does not draw is built from those (rutas.comment_template). Without a base
        nothing is sent, and the error says why the page's templates did not read (rutas.template_diagnostic)."""
        found = rutas.templates(page, rutas.COMMENT)
        try:
            template = rutas.comment_template(found, aid, parent)
        except PARSE_ERRORS:
            template = None
        if not template:
            raise LinkedInError('La página del post no trae la caja de comentarios; no se envió nada.',
                                kind='template_missing', detail=rutas.template_diagnostic(page, rutas.COMMENT))
        return template

    def _comment_write(self, aid, parent, text, operation, page=None):
        """The createComment write for the post's box (or a reply to `parent`), built from the post page (read here
        unless given) and not sent."""
        if not isinstance(text, str) or not text.strip():
            raise invalid('Texto del comentario')
        if page is None:
            page = self._page(rutas.post_page(aid), operation)
        template = self._comment_template(page, aid, parent)
        try:
            states = rutas.comment_states(template, text)
        except PARSE_ERRORS:
            raise LinkedInError('La caja de comentarios cambió; no se envió nada.', kind='template_missing',
                                detail={'faltan': rutas.comment_gaps(template)}) from None
        return self._draft(template, operation, states, rutas.POST_SCREEN)

    def comment_writes(self, post_id, parent, text='prueba'):
        """For the canary: one read of the post page and, for create_comment and comment_in_thread (a reply to
        `parent`), the write each would send or the LinkedInError that would stop it. NOTHING is sent: the caller only
        checks the Requests (permitidas.check). The page read's own errors (the session, the service) are raised."""
        aid, cid = activity_id(post_id), comment_id(parent)
        page = self._page(rutas.post_page(aid), 'comment_template')
        out = {}
        for operation, reply_to in (('create_comment', None), ('comment_in_thread', cid)):
            try:
                out[operation] = self._comment_write(aid, reply_to, text, operation, page)
            except LinkedInError as exc:
                out[operation] = exc
        return out

    def _written(self, text, stream, aid, thread=None):
        """What a comment write returns. Its answer draws the comment list again with the new comment in it: the id
        is read there (its time is in the id); '' when the answer does not name exactly one, and the callers then
        find it by reading (own comment with the same text)."""
        cid = lectura.written_comment(stream, aid, thread)
        return {'id': cid, 'text': text, 'created_at': lectura.activity_time(cid) if cid else None, 'is_sender': True,
                'thread_id': thread, 'reply_counter': None, 'reaction_counter': None,
                'author': lectura.user(self.me.get('fsd', ''), self.me.get('public_id', ''), kind='individual')}

    def _comment(self, aid, parent, text, operation):
        return self._sent(self._comment_write(aid, parent, text, operation))

    def create_comment(self, post_id, text):
        """Two calls: the post page (for the box's template) and the write."""
        aid = activity_id(post_id)
        return self._written(text, self._comment(aid, None, text, 'create_comment'), aid)

    def comment_in_thread(self, post_id, comment, text):
        """Two calls: the post page and the write, on any comment of the post (see _comment_template). The text goes
        as it is: no mention of the comment's author is added, and a request carrying one is refused."""
        aid, cid = activity_id(post_id), comment_id(comment)
        return self._written(text, self._comment(aid, cid, text, 'comment_in_thread'), aid, cid)

    def react_to_comment(self, post_id, comment, reaction):
        kind, aid, cid = reaction_type(reaction), activity_id(post_id), comment_id(comment)
        self._write(rutas.comment_reaction(aid, cid, kind), 'react_to_comment')
        return {'reaction': reaction}

    def add_reaction(self, post_id, reaction):
        kind, aid = reaction_type(reaction), activity_id(post_id)
        self._write(rutas.reaction(aid, kind), 'add_reaction')
        return {'reaction': reaction}

    # --- network -----------------------------------------------------------------------------------------------------
    def search_people(self, keywords, location=None, profile_language=None):
        """The people search page (one call): 10 results with their profile and member ids, and the public id of the
        first few. The page does not carry names, headlines, places or distance, and they are NOT read here (one
        profile read per result): they come empty and the caller's capped profile read fills them when it needs them
        (red._enrich, as for a commenter)."""
        if not isinstance(keywords, str) or not keywords.strip():
            raise invalid('Búsqueda')
        regions = [str(r) for r in location or [] if str(r).isdigit()] or None
        languages = [str(l) for l in profile_language or [] if re.fullmatch(r'[a-z]{2}', str(l))] or None
        html = self._page(rutas.search_page(keywords, regions, languages), 'search_people')
        found = self._read(lectura.search_results, html)
        own = self.me.get('fsd')
        for row in found:
            if row['member']:
                self.members[row['id']] = row['member']
        return [dict(lectura.user(row['id'], row['public_identifier'], kind='individual'), location='',
                     network_distance='SELF' if row['id'] == own else '', signals={}) for row in found]

    def _geo_template(self):
        """The location typeahead request: the search page names a lazy filter bar, the filter bar carries the
        typeahead (two calls, once per client). The one fired on focus ignores the text (`emptyStateKeyword`)."""
        if self.geo:
            return self.geo
        html = self._page(rutas.search_page('a'), 'search_parameters')
        try:
            start = html.index(f'"newComponentId":"{rutas.FILTER_BAR}"')
            action = json.JSONDecoder().raw_decode(html, html.rindex('{"$type"', 0, start))[0]
            body = {'componentId': rutas.FILTER_BAR, 'clientArguments': {
                **action['requestedArguments'], 'states': [], 'screenId': rutas.SEARCH_SCREEN, 'knownTemplateIds': []}}
        except PARSE_ERRORS:
            raise LinkedInError('La página de búsqueda no trae la barra de filtros.', kind='template_missing') from None
        bar = self._send(Request('POST', rutas.sdui(rutas.FILTER_BAR, 'component'), 'sdui', body,
                                 operation='search_parameters'))
        typing = [t for t in rutas.templates(rutas.unescape(bar), rutas.GEO_TYPEAHEAD)
                  if 'emptyStateKeyword' not in ((t.get('requestedArguments') or {}).get('payload') or {})]
        if not typing or not isinstance(typing[0]['requestedArguments']['payload'].get('keywordsField'), dict):
            raise LinkedInError('La barra de filtros no trae el typeahead de ubicación.', kind='template_missing')
        self.geo = typing[0]
        return self.geo

    def search_parameters(self, kind, keywords, limit=5):
        """Location ids for the people search (three calls the first time, then one). Only locations exist here."""
        if kind != 'LOCATION':
            raise LinkedInError('Solo hay parámetros de ubicación.', kind='invalid')
        template = self._geo_template()
        field = template['requestedArguments']['payload']['keywordsField']
        body = rutas.envelope(template, [rutas.state(field.get('key'), 'stringValue', keywords,
                                                     field.get('namespace') or 'MemoryNamespace')], rutas.SEARCH_SCREEN)
        stream = self._send(Request('POST', rutas.sdui(rutas.GEO_TYPEAHEAD), 'sdui', body, operation='search_parameters'))
        return self._read(lectura.places, stream)[:int(limit)]

    # --- job offers (docs/plan-ofertas-empleo.md; the pages observed on 2026-12-13) ----------------------------------
    def search_jobs(self, keywords, location=None, remote=True, days=1, page=1, easy_apply=False):
        """One page of the job search (one call): up to 25 cards with the title, the company and the place."""
        if not isinstance(keywords, str) or not keywords.strip():
            raise invalid('Búsqueda')
        geo = str(location) if str(location or '').isdigit() else None
        if not (isinstance(page, int) and 1 <= page <= 40) or not (isinstance(days, int) and 0 <= days <= 30):
            raise invalid('Página o días de la búsqueda')
        html = self._send(Request('GET', rutas.jobs_page(keywords.strip(), geo, bool(remote), days, page, bool(easy_apply)), 'page',
                                  operation='search_jobs'))
        return self._read(lectura.job_cards, html)

    def get_job(self, job_id):
        """One offer (one call): its page, with the description and how it is applied to."""
        if not rutas.JOB_ID.fullmatch(str(job_id or '')):
            raise invalid('Identificador de oferta')
        html = self._send(Request('GET', rutas.job_page(job_id), 'page', operation='get_job'))
        found = self._read(lectura.job, html, str(job_id))
        if not found:
            raise LinkedInError('LinkedIn: la página no trae la oferta pedida.', kind='not_found', status=404)
        return found

    def _application(self,job_id,action,session=None,values=None,data=None):
        if not rutas.JOB_ID.fullmatch(str(job_id or '')):raise invalid('Identificador de oferta')
        body={'action':action}
        if session is not None:body['session']=session
        if action=='fill':body['values']=values
        if action=='agent':body['data']=data
        return self._send(Request('POST',rutas.job_page(job_id),'application',body,action=='submit','application_'+action))

    def application_open(self,job_id):return self._application(job_id,'open')
    def application_fill(self,job_id,session,values):return self._application(job_id,'fill',session,values)
    def application_advance(self,job_id,session):return self._application(job_id,'advance',session)
    def application_submit(self,job_id,session):return self._application(job_id,'submit',session)
    def application_discard(self,job_id,session):return self._application(job_id,'discard',session)
    # The general agent: started with the member's data, then asked how it is going (it takes minutes, not one call).
    def application_agent(self,job_id,data):return self._application(job_id,'agent',data=data)
    def application_agent_status(self,job_id,session):return self._application(job_id,'agent_status',session)

    def follow_user(self, user_id):
        """One write. It needs the member id: the read that found the person keeps it (profile, comment, search);
        otherwise the profile is read first."""
        fsd = self._profile_id(user_id, 'follow_user')
        member = self.members.get(fsd) or self._person(fsd, 'follow_user')['member']
        if not member:
            raise LinkedInError('LinkedIn: perfil sin id de miembro; no se envió nada.', kind='not_found')
        self._sent(self.follow_request(member))
        return {'user_id': user_id}

    def follow_request(self, member):
        """The follow write for a member id, built and not sent (the canary checks it)."""
        return self._draft(rutas.follow(member), 'follow_user')

    def send_invitation(self, user_id, note=None):
        """One write (the profile read first only for a public id). Answering it, LinkedIn also makes the account
        follow the person. A refusal is NoteQuota only when LinkedIn's code proves the note alone was refused."""
        fsd = self._profile_id(user_id, 'send_invitation')
        if note and len(note) > rutas.NOTE_LIMIT:
            raise invalid('Nota de invitación')
        request = Request('POST', rutas.voyager(rutas.INVITE), 'voyager', rutas.invitation(fsd, note or ''), True,
                          'send_invitation')
        try:
            answer = self._send(request)
        except LinkedInError as exc:
            if note and exc.kind.startswith('linkedin/') and exc.kind.split('/', 1)[1] in NOTE_QUOTA_CODES:
                raise NoteQuota('LinkedIn: cuota de notas agotada; no se creó la invitación.', exc.status) from None
            raise
        return {'id': lectura.invitation_id(answer), 'type': 'sent', 'created_at': None, 'message': note or '',
                'user': lectura.user(fsd, kind='individual')}

    def list_invitations(self, kind, limit=100):
        """Received or sent connection invitations (one call). Received ones keep their shared secret for accepting."""
        if kind not in ('sent', 'received'):
            raise LinkedInError('Tipo de invitación inválido.', kind='invalid')
        count = max(1, min(int(limit), 100))
        if kind == 'received':
            answer = self._get(rutas.RECEIVED_INVITATIONS, {'q': 'receivedInvitation', 'start': 0, 'count': count,
                                                            'includeInsights': 'true'}, 'list_invitations')
        else:
            answer = self._get(rutas.SENT_INVITATIONS, {'q': 'invitationType', 'invitationType': 'CONNECTION',
                                                        'start': 0, 'count': count}, 'list_invitations')
        rows, secrets = self._read(lectura.invitations, answer, kind, self.members)
        if kind == 'received':
            self.secrets.update(secrets)
        return rows[:int(limit)]

    def accept_invitation(self, request_id):
        """One write with the invitation's shared secret, kept by the received list read just before; without it the
        list is read once more."""
        iid = str(request_id or '')
        if not rutas.COMMENT_ID.fullmatch(iid):
            raise invalid('Identificador de invitación')
        if iid not in self.secrets:
            self.list_invitations('received')
        if iid not in self.secrets:
            raise LinkedInError('La invitación ya no está entre las recibidas; no se envió nada.',
                                kind='invitation_gone', status=404)
        self._send(self.accept_request(iid))
        return {'request_id': request_id}

    def accept_request(self, iid):
        """The acceptance of a received invitation with its kept secret, built and not sent (the canary checks it)."""
        return Request('POST', rutas.voyager(rutas.ACCEPT.format(iid)), 'voyager',
                       rutas.acceptance(iid, self.secrets[iid]), True, 'accept_invitation')

    # --- inbox reads (nothing in these two sends, marks or edits a message) ----------------------------------------
    def list_chats(self, limit=20, inbox='CLASSIC_PRIMARY'):
        """The account's own conversations (one call, /me once). Company page inboxes are not read here."""
        if inbox != 'CLASSIC_PRIMARY':
            return []
        own = self._own()
        answer = self._graphql(rutas.CONVERSATION_QUERIES, {'mailboxUrn': quote(f'urn:li:fsd_profile:{own["fsd"]}', safe='')},
                               rutas.CONVERSATIONS, rutas.MESSAGING, 'list_chats')
        return self._read(lectura.chats, answer, own['fsd'])[:int(limit)]

    def list_chat_messages(self, chat_id, limit=10):
        """The newest messages of a chat (one call, /me once): `chat_id` is the thread id list_chats gives."""
        if not rutas.THREAD.fullmatch(str(chat_id or '')):
            raise invalid('Identificador de conversación')
        own = self._own()
        urn = f'urn:li:msg_conversation:(urn:li:fsd_profile:{own["fsd"]},{chat_id})'
        answer = self._graphql(rutas.MESSAGE_QUERIES, {'conversationUrn': quote(urn, safe='')}, rutas.MESSAGES,
                               rutas.MESSAGING, 'list_chat_messages')
        return self._read(lectura.messages, answer, own['fsd'])[:int(limit)]


    # --- a first message to a 1st-degree connection (owner's decision of 2026-12-18) -------------------------------
    # Both are fixed DOM operations of the navegador service on the member's profile page (navegador/mensajes.py),
    # never a Voyager call. The service keeps the send off until its own switch is on, and refuses unless the screen is
    # the one it knows. Nothing here answers a thread the member wrote in, marks, edits or deletes a message.
    def _message(self, user_id, action, **fields):
        member = str(user_id or '')
        if member == 'me' or not rutas.MEMBER.fullmatch(member):
            raise invalid('Identificador de perfil')
        return self._send(Request('POST', rutas.profile_page(member), 'message', {'action': action, **fields},
                                  action == 'send', 'message_' + action))

    def message_box(self, user_id, force=False):
        """What the member's message box shows (one profile load, one click on «Enviar mensaje», nothing typed or
        sent): her degree, the thread's counts and directions, the composer, the send control, any wall, and a digest
        of the markup without message contents. `user_id`: her public identifier or profile id. The click only
        happens when she reads as a 1st-degree connection, unless `force` (elsewhere it may open an InMail composer)."""
        return self._message(user_id, 'box', **({'force': True} if force else {}))

    def message_send(self, user_id, text, expect='empty', count=0):
        """ONE message typed and sent in her box (a write). `expect`/`count` say what the thread must show first:
        'empty' (count 0), or 'last_from_me' with the `count` messages the account already sent and none of hers.
        The service verifies the message is the thread's last outgoing one; when it cannot, the write is Uncertain."""
        why = rutas.message_text(text)
        if why:
            raise LinkedInError(f'Texto de mensaje {why}; no se envió nada.', kind='invalid')
        if not rutas.message_expectation(expect, count):
            raise invalid('Estado esperado de la conversación')
        return self._message(user_id, 'send', text=text, expect=expect, count=count)
