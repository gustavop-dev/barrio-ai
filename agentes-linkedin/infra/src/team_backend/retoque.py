"""A comment of Gustavo on a ready piece goes back to the team (cycle `retoque_pieza`).

When he comments a piece that is ready and has not gone out, that version does not publish: its proposal is
superseded first. The director reads the comment and decides: only an opinion (nothing changes), new text, a new
image, or both. A new text goes through the rules and the verifier again, with the usual repair round. A photo comment
becomes IMG's edit instruction, from the original photo, with the same visual check; if no edit passes, the director
has already decided whether the post stands with an infographic or is postponed. The package is bound again and a new
proposal goes to the policy gate (Jev) at the same hour when his veto window still fits, otherwise at the next free
slot. Nothing here approves or publishes; a failure never publishes the old version: the piece is blocked and his
ideas go back to the editorial table.

A ready piece whose last version the lead (or the policy) discarded is reworked too: his comment is an order, and the
discard only said that version does not go out. The photos and ideas the discard released are taken back first.
"""
import os
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from . import (capturas, compuertas, editor_visual, editorial, galeria_fotos, guardas, identidad, imagenes, miembros, operador, orientacion, orquestacion,
               urgente)
from .grafo import load_graph
from .models import ActionExecution, ActionProposal, Capture, ConnectorAccount, CycleLedger, EditorialPiece, GalleryPhoto, Job

CYCLE = 'retoque_pieza'
GATE_EDGE = 'pieza_diaria_gate_0'
OPEN = (ActionProposal.State.PROPOSED, ActionProposal.State.APPROVED)
FROZEN = ('primary_reader', 'modality', 'pillar', 'thesis', 'approach', 'format', 'reader_value', 'evidence',
          'success_criterion', 'avoid')
PHOTO_ATTEMPTS = 2


def min_usd():
    """A rework (director, verifier, one edit and its checks) reserves about this much."""
    return Decimal(os.environ.get('EDITORIAL_REWORK_MIN_USD', '1'))


def open_proposal(piece):
    return piece.proposals.filter(state__in=OPEN, execution__isnull=True).order_by('-created_at').first()


def discarded(piece):
    """The last version of the piece when the lead or the policy discarded it and no rework has claimed it yet."""
    last = piece.proposals.order_by('-created_at').first()
    if (last is None or last.state != ActionProposal.State.DISCARDED or (last.review or {}).get('reworked_by')
            or ActionExecution.objects.filter(proposal=last).exists()):
        return None
    return last


def eligible(piece, now=None):
    """The version his comment reworks on a ready piece that has not gone out yet (its open proposal, or the last one
    when the lead discarded it), or None: then the comment is only noted."""
    now = now or timezone.now()
    if piece is None or piece.state != EditorialPiece.State.READY or piece.scheduled_for <= now:
        return None
    return open_proposal(piece) or discarded(piece)


def rescatable(piece, now=None):
    """A blocked piece his comment can still change (EDI-23, «Pedir un cambio»): the rework reopens it first."""
    from . import rescate
    current = rescate.options(piece, now)
    return bool(current and current['change'] and current['kind'] != 'lider')


def gate_left(piece):
    """Leader reviews left in the piece's own cycle: each new version needs one."""
    row = CycleLedger.objects.filter(cycle='pieza_diaria', key=str(piece.id)).first()
    edge = next(e for e in load_graph()['edges'] if e['id'] == GATE_EDGE)
    if row is None:
        return edge['max_calls_per_cycle']  # legacy piece without a cycle: its gate runs without one
    if row.state == 'stopped':
        return 0
    used = sum(GATE_EDGE in call.get('edges', [call.get('edge')]) for call in row.progress_ledger.get('calls', {}).values())
    return edge['max_calls_per_cycle'] - used


def _clip(text, limit=300):
    text = ' '.join((text or '').split())
    return text if len(text) <= limit else text[:limit - 1] + '…'


def _record(capture, state, text, **extra):
    """The comment keeps its place (NOTED) and says what the team did with it."""
    capture.refresh_from_db()
    capture.routed_to = dict(capture.routed_to or {}, rework=dict(extra, state=state, at=timezone.now().isoformat()))
    capture.outcome = capturas._outcome('anotado', _clip(text, 500), f'/calendario/pieza/{capture.context_id}')
    capture.save(update_fields=['routed_to', 'outcome'])
    return capture


def _notice(kind, title, detail, piece, ref):
    from .notificaciones import avisar, de_contenido
    avisar(kind, title, detail[:300], link=f'/calendario/pieza/{piece.id}', ref=ref, member=de_contenido(piece))


# --------------------------------------------------------------------------- entry point (job process_capture)

def run(capture):
    """After `capturas.process` routed a comment on a ready piece. Business outcomes never raise."""
    piece = EditorialPiece.objects.filter(id=capture.context_id).first()
    if capture.state != Capture.State.NOTED or (capture.routed_to or {}).get('rework') != 'pending':
        return capture
    old = eligible(piece)
    blocked = old is None and rescatable(piece)
    if old is None and not blocked:
        busy = piece is not None and piece.state == EditorialPiece.State.READY and piece.scheduled_for > timezone.now()
        return _record(capture, 'sin_cambios', 'El equipo ya está rehaciendo esta pieza; tu comentario queda para el equipo.' if busy
                       else 'La pieza ya no estaba pendiente de publicar; queda como comentario para el equipo.')
    day = f'{piece.slot_date:%d/%m}'
    if gate_left(piece) < 1 or editorial.budget_left() < min_usd():
        why = ('ya no le quedan revisiones del líder en su ciclo' if gate_left(piece) < 1
               else 'no queda presupuesto de IA para rehacerla hoy')
        after = ('Sigue bloqueada: puedes desestimar el bloqueo en su detalle.' if blocked
                 else 'Esa versión ya no sale.' if old.state == ActionProposal.State.DISCARDED
                 else 'Si no quieres que salga así, vétala en su detalle.')
        _notice('piece_blocked', f'No pude rehacer la pieza del {day}', f'Tu comentario quedó anotado, pero {why}. {after}',
                piece, f'piece_rework:{capture.id}')
        return _record(capture, 'sin_retoque', f'Quedó anotado, pero {why}. {after}')
    if blocked:
        from . import rescate
        try:
            old = rescate.base_for_change(piece, capture)
        except ValueError as exc:
            return _record(capture, 'sin_retoque', f'No pude reabrirla ({_clip(str(exc), 200)}). Sigue bloqueada: '
                           'puedes desestimar el bloqueo en su detalle.')
        piece.refresh_from_db()
    if not _hold(old, capture):
        return _record(capture, 'sin_cambios', 'La pieza ya se estaba publicando; tu comentario queda para el equipo.')
    try:
        if old.state == ActionProposal.State.DISCARDED:
            _revive(piece)
        return _rework(capture, piece, old)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, (ValueError, orquestacion.CycleStopped)) else 'error interno al rehacerla'
        _fail(capture, piece, reason)
        if not isinstance(exc, (ValueError, orquestacion.CycleStopped)):
            raise
        return capture


def _hold(old, capture):
    """The commented version never publishes: supersede it unless it is already being executed. A discarded version
    already does not publish: the rework only claims it, so a second comment does not start a second rework."""
    with transaction.atomic():
        proposal = ActionProposal.objects.select_for_update().get(pk=old.pk)
        if ActionExecution.objects.filter(proposal=proposal).exists():
            return False
        if proposal.state == ActionProposal.State.DISCARDED:
            if (proposal.review or {}).get('reworked_by') or proposal.piece.proposals.filter(created_at__gt=proposal.created_at).exists():
                return False
            proposal.review = dict(proposal.review or {}, reworked_by=str(capture.id))
            proposal.save(update_fields=['review'])
            operador._audit(None, 'editorial.rework_after_discard', proposal.id, capture=str(capture.id))
            return True
        if proposal.state not in OPEN:
            return False
        proposal.state = ActionProposal.State.SUPERSEDED
        proposal.decided_at = timezone.now()
        proposal.decision_note = f'{identidad.owner_name(proposal.account)} la comentó: el equipo la rehace antes de publicarla'
        proposal.save(update_fields=['state', 'decided_at', 'decision_note'])
        operador._audit(None, 'operator.superseded', proposal.id, reason='comment', capture=str(capture.id))
    return True


def _revive(piece):
    """Take back what the discard released (capturas.release_ideas): the piece's photos (when another piece chose or
    published one meanwhile, the rework fails and the piece is postponed) and the ideas whose last attempt was this
    piece and that no other piece reserved since."""
    for row in piece.images.exclude(source_photo=None).select_related('source_photo'):
        photo = row.source_photo
        if photo.chosen_piece_id not in (None, piece.id) or photo.state == GalleryPhoto.State.PUBLISHED:
            raise ValueError('Su foto ya la usa otra pieza')
        if photo.chosen_piece_id is None:
            photo.state = GalleryPhoto.State.EDITED if row.edited else GalleryPhoto.State.CHOSEN
            photo.chosen_piece, photo.chosen_for = piece, piece.slot_date
            photo.save(update_fields=['state', 'chosen_piece', 'chosen_for'])
    pid = str(piece.id)
    for capture in Capture.objects.filter(state=Capture.State.IDEA, publish_asap_expected_slot__isnull=True,
                                          routed_to__intentos_en__contains=[pid]):
        routed = dict(capture.routed_to or {})
        if routed['intentos_en'][-1:] != [pid]:
            continue
        routed.update(intentos=max(routed.get('intentos', 1) - 1, 0), intentos_en=routed['intentos_en'][:-1])
        capture.routed_to = routed
        capture.save(update_fields=['routed_to'])
        capturas.mark_used([capture.id], piece)


def _fail(capture, piece, reason):
    """Nothing publishes: the piece is blocked and his ideas (and photos) go back to the table to be redone."""
    with transaction.atomic():
        piece = EditorialPiece.objects.select_for_update().get(pk=piece.pk)
        piece.state = EditorialPiece.State.BLOCKED
        piece.note = (f'No se pudo aplicar el comentario de {identidad.owner_name(piece.account)}: ' + reason)[:2000]
        piece.save(update_fields=['state', 'note', 'updated_at'])
        operador._audit(None, 'editorial.rework_failed', piece.id, capture=str(capture.id), reason=reason[:500])
    capturas.release_ideas(piece, 'no se pudo aplicar tu comentario')
    urgente.assign_slots(member=piece.member)  # her calendar (organizaciones, phase 4)
    _notice('piece_blocked', f'No pude rehacer la pieza del {piece.slot_date:%d/%m}',
            f'{reason}. No sale así: tus ideas vuelven a la mesa editorial para rehacerla.', piece, f'piece_rework:{capture.id}')
    _record(capture, 'aplazada', f'No pude aplicarlo ({_clip(reason, 200)}); la pieza no sale así y tus ideas vuelven a la mesa.',
            reason=reason[:500])


def pending_comments(now=None):
    """Comments he left on a ready piece AFTER its current version was proposed, before this flow existed: they asked
    for a change that nobody applied (the director only read earlier ones as feedback)."""
    rows = []
    for capture in Capture.objects.filter(context_type='pieza', state=Capture.State.NOTED).order_by('created_at'):
        if 'rework' in (capture.routed_to or {}):
            continue
        piece = EditorialPiece.objects.filter(id=capture.context_id).first()
        proposal = eligible(piece, now)
        if proposal is not None and capture.created_at > proposal.created_at:
            rows.append((capture, piece, proposal))
    return rows


def apply_pending(now=None):
    """Ops (management command retocar_comentarios --aplicar): run the rework for each pending comment, oldest first."""
    done = []
    for capture, piece, _ in pending_comments(now):
        capture.routed_to = dict(capture.routed_to or {}, rework='pending')
        capture.save(update_fields=['routed_to'])
        done.append(run(capture))
    return done


# --------------------------------------------------------------------------- the rework

def _image_context(piece):
    photos = {p['id']: p for p in editor_visual.gallery(piece)}
    rows = list(piece.images.order_by('position'))
    return {'kind': piece.image_kind, 'reason': piece.image_reason,
            'images': [{'kind': r.kind, 'alt': r.alt, 'edited': r.edited, 'cropped': r.cropped, 'reason': r.reason,
                        'edit_instruction': (r.review or {}).get('instruction', '')} for r in rows],
            'photos': [{'id': str(r.source_photo_id), 'note': photos.get(str(r.source_photo_id), {}).get('note', ''),
                        'ai_edit': r.ai_edit} for r in rows if r.source_photo_id],
            'design': piece.image_spec or None}


def _rework(capture, piece, old):
    user = capture.created_by
    job = Job.objects.filter(id=capturas.job_id(capture)).first()
    runtime = orquestacion.Runtime.open(CYCLE, str(capture.id), user, job,
        facts={'piece': str(piece.id), 'capture': str(capture.id), 'proposal': str(old.id)},
        plan=['decidir', 'texto_si_hace_falta', 'verificar', 'imagen_si_hace_falta', 'reamarrar', 'propuesta'])
    with runtime.session():
        try:
            record = _apply(capture, piece, old)
        except ValueError as exc:
            runtime.finish({'state': 'failed', 'reason': str(exc)[:500]})
            raise
        runtime.finish(record)
    return _propose(capture, piece, old, record)


def _apply(capture, piece, old):
    member = miembros.member_for_account(piece.account)  # her memory and orientation (organizaciones, phase 4)
    public, private = guardas.blocks(member)
    memory = {'public_facts': public, 'private_guidance': private, 'orientation': orientacion.text(member)}
    frozen = {k: piece.brief.get(k) for k in FROZEN}
    claims = piece.verification.get('claims') or piece.selection.get('claims') or []
    blocked = (piece.verification or {}).get('verdict') == 'blocked'
    extra = {'bloqueo': piece.verification.get('blocking_reasons') or []} if blocked else {}
    # His own words in the ideas the piece used stay a backing for what he tells about himself (editorial.owner_captures).
    # A piece prepared before brief['own_captures'] gives none here (legacy=False): its requests stay the ones of before.
    own = editorial.owner_captures(piece, legacy=False)
    # photo_evidence: what is visible in the photos a piece was built on (only such a piece; galeria_fotos.py).
    decision, model = editorial._call_stage(piece, 'retoque', galeria_fotos.with_photos(editorial.with_own(dict(memory, comment=capture.text,
        text=piece.final_text, brief=frozen, claims=claims, image=_image_context(piece), sources=piece.signals, **extra), own), piece))
    kind = decision.get('decision')
    record = {'capture': str(capture.id), 'decision': kind, 'reason': decision.get('reason', ''),
              'changes': decision.get('changes') or [], 'summary': decision.get('summary_for_gustavo', ''), 'model': model,
              'previous_proposal': str(old.id), 'previous_text_sha256': editorial._sha(old.payload.get('text', '')),
              'previous_media': old.payload.get('media'), 'text_changed': False, 'image_changed': False}
    if kind in ('texto', 'ambos'):
        record['text_changed'] = _rewrite(piece, decision, memory, frozen, public, private, capture, own)
    route = decision.get('image_route') if kind in ('imagen', 'ambos') else 'ninguna'
    client = imagenes.connector.ImageConnector()
    instruction = (decision.get('image_instruction') or '').strip() or capture.text
    if route == 'editar_foto' and not piece.images.exclude(source_photo=None).exists():
        route = 'infografia'  # nothing to edit: the director's other image route
    if route == 'editar_foto':
        attempts = _edit_photos(piece, instruction, client, public, capture)
        record['photo_attempts'] = attempts
        if attempts[-1:] != ['ok']:
            if decision.get('if_image_fails') != 'infografia':
                raise ValueError('La edición de la foto no pasó la revisión visual (' + '; '.join(attempts)[:300] + ')')
            route = record['fallback'] = 'infografia'
        record['image_changed'] = True
    if route in ('infografia', 'carrusel') and galeria_fotos.fixed_ids(piece):
        # A post built on his photos talks about them and was judged with them: a rework may edit them, never put an
        # infographic or a carousel in their place.
        raise ValueError('El post nació de sus fotos y habla de ellas: no se cambia su imagen por una infografía o un carrusel')
    if route in ('infografia', 'carrusel'):
        # «carrusel»: he asked for one, so the image becomes a carousel whatever it was; «infografia» redesigns it.
        _redesign(piece, public, private, client, [instruction], kind='carrusel' if route == 'carrusel' else None)
        record['image_changed'] = True
    elif record['text_changed'] and piece.image_kind in ('infografia', 'carrusel'):
        record['design_recheck'] = _recheck_design(piece, public, private, client)
    if kind in ('imagen', 'ambos', 'texto') and not (record['text_changed'] or record['image_changed']):
        raise ValueError('El director no dejó un cambio que aplicar')
    gone = galeria_fotos.missing(piece)
    if gone:
        raise ValueError(gone)
    editor_visual.bind(piece, public, private, rework=str(capture.id))
    problems = imagenes.issues(piece, imagenes.manifest(piece))
    if problems:
        raise ValueError('; '.join(problems))
    record['media'] = imagenes.manifest(piece)
    return record


def _rewrite(piece, decision, memory, frozen, public, private, capture, own=None):
    """His text change, through the same rules, verifier and single repair round as any final text."""
    new = (decision.get('final_text') or '').strip()
    if not new:
        raise ValueError('El director no dejó el texto nuevo')
    if new == piece.final_text:
        return False
    claims = decision.get('claims') or []
    review, reasons, issues = editorial._check(piece, memory, frozen, new, claims, public, private, own=own)
    repair = None
    if reasons and editorial.repair_enabled() and editorial._findings(review, issues):
        repair, new, claims, review, reasons, issues = editorial._repair_round(
            piece, memory, frozen, new, claims, review, reasons, issues, public, private, own=own)
    reasons, observations = editorial.settle(piece, review, reasons, issues, claims)  # only hard findings stop his change
    if reasons:
        raise ValueError('El texto nuevo no pasó la verificación: ' + '; '.join(reasons)[:400])
    piece.final_text = new
    piece.verification = dict(review or {}, model_verdict=(review or {}).get('verdict'), verdict='ready_for_execution',
        blocking_reasons=[], rules=issues, text_sha256=editorial._sha(new), claims=claims, rework=str(capture.id),
        observations=observations, **({'repair': repair} if repair else {}),
        conteo_reglas=compuertas.rule_tally([], review, repair, compuertas.gate_policy(piece)))
    piece.save(update_fields=['final_text', 'verification', 'updated_at'])
    return True


def _edit_photos(piece, instruction, client, public, capture):
    """Edit each photo of the piece from its original with his instruction; the visual check decides. Returns the
    attempts (the last one is 'ok' when every photo passed)."""
    if not imagenes.can_edit(client):
        return ['edición no disponible (proveedores o claves)']
    rows = list(piece.images.exclude(source_photo=None).select_related('source_photo').order_by('position'))
    accepted, attempts = [], []
    for row in rows:
        raw = imagenes.read(row.source_photo.image)
        for n in range(1, PHOTO_ATTEMPTS + 1):
            try:
                candidate, review, size = imagenes.edit_photo(piece, row.source_photo, raw, instruction, client, public,
                                                              suffix=f':retoque:{capture.id}:{n}', from_gustavo=True)
            except (ValueError, OSError) as exc:
                attempts.append(_clip(str(exc), 200))
                continue
            if review.get('ok') and review.get('sha256') == [imagenes.sha(candidate)]:
                accepted.append((row, candidate, review, size))
                break
            attempts.append(_clip('; '.join(review.get('reasons') or ['comprobación desfavorable']), 200))
            imagenes.keep_rejected(row, candidate, review, size)  # IMG-10: he sees the rejected edit and judges it
            row.save(update_fields=['data'])
        else:
            return attempts  # one photo did not pass: the piece does not go out half edited
    with transaction.atomic():
        for row, candidate, review, size in accepted:
            row.image.save('edicion.png', ContentFile(candidate), save=False)
            row.mime = 'image/png'
            row.width, row.height = size
            row.sha256 = imagenes.sha(candidate)
            row.edited, row.cropped = True, False  # the edit starts from the original: no plain crop is left in it
            row.data = {k: v for k, v in (row.data or {}).items() if k != 'crop'}
            row.review = dict(review, instruction=instruction)  # the next comment edits the original again: it keeps this
            row.reason = _clip(f'Comentario de {identidad.owner_name(piece.account)}: ' + capture.text, 1000)
            imagenes.forget_rejected(row)
            row.save()
            row.source_photo.state = 'editada'
            row.source_photo.save(update_fields=['state'])
        piece.image_review = dict(piece.image_review, ok=True,
                                  sha256=list(piece.images.order_by('position').values_list('sha256', flat=True)))
        piece.save(update_fields=['image_review', 'updated_at'])
    return attempts + ['ok']


def _redesign(piece, public, private, client, findings, kind=None, reason=None):
    """A new infographic (or carousel) from the current text, with his comment as the designer's finding. `kind`:
    the format he asked for; otherwise an infographic or carousel keeps its own, and anything else becomes one.
    `reason`: the image's reason (by default, his comment's)."""
    if not (isinstance(client, imagenes.connector.FakeImageConnector) or imagenes.connector.available('anthropic')):
        raise ValueError('Sin proveedor visual para rehacer la imagen')
    binding = piece.image_review.get('visual_binding', {})
    with transaction.atomic():
        imagenes.release(piece)  # a replaced photo goes back to the gallery
        piece.images.all().delete()
        target = kind or (piece.image_kind if piece.image_kind in ('infografia', 'carrusel') else 'infografia')
        if piece.image_kind != target:
            piece.image_kind, piece.image_spec = target, {}
        piece.image_reason = reason or _clip(f'Rehecha por un comentario de {identidad.owner_name(piece.account)}', 500)
        piece.image_review = {'started': True, 'visual_binding': binding}
        piece.save(update_fields=['image_kind', 'image_spec', 'image_reason', 'image_review', 'updated_at'])
    result = imagenes.design(piece, public, private, client, findings=findings, previous=piece.image_spec or None)
    piece.image_review = dict(result, visual_binding=binding)
    piece.save(update_fields=['image_review', 'image_document', 'image_document_sha256', 'updated_at'])


def _recheck_design(piece, public, private, client):
    """The text changed and the infographic stays: the visual check reads it again against the new text."""
    from .research import editorial_sources
    if not (isinstance(client, imagenes.connector.FakeImageConnector) or imagenes.connector.available('anthropic')):
        raise ValueError('Sin revisión visual para la infografía con el texto nuevo')
    rows = list(piece.images.order_by('position'))
    images = [imagenes.read(r.image) for r in rows]
    review = imagenes._check_call(piece, images, {'post': piece.final_text, 'design': piece.image_spec,
        'public_facts': public, 'sources': editorial_sources(piece)}, client, key='check:retoque:texto')
    if review.get('ok') and review.get('sha256') == [r.sha256 for r in rows]:
        for row in rows:
            row.review = review
            row.save(update_fields=['review'])
        piece.image_review = dict(piece.image_review, ok=True, sha256=review['sha256'])
        piece.save(update_fields=['image_review', 'updated_at'])
        return 'ok'
    _redesign(piece, public, private, client, review.get('reasons') or ['La infografía no encaja con el texto nuevo'])
    return 'rediseñada'


# --------------------------------------------------------------------------- new version

def _when(piece, changed, now):
    """The same hour when his veto window still fits (any future hour if nothing changed), otherwise the next free slot."""
    margin = urgente.veto_window() if changed else timedelta(0)
    if piece.scheduled_for > now + margin and operador.within_window(piece.scheduled_for):
        return piece.scheduled_for, False
    when = urgente.free_slot(piece.account, now, exclude_piece=piece.id)
    if when is None:
        raise ValueError('No hay un hueco libre que respete tu plazo de veto en los próximos días')
    return when, True


def _propose(capture, piece, old, record):
    changed = record['text_changed'] or record['image_changed']
    now = timezone.now()
    with transaction.atomic():
        ConnectorAccount.objects.select_for_update().get(pk=piece.account_id)  # same lock as the slot assignment
        piece = EditorialPiece.objects.select_for_update().get(pk=piece.pk)
        when, moved = _when(piece, changed, now)
        if moved:
            # A free window has no other piece: a second post of the day moved there is that day's only post.
            piece.scheduled_for, piece.slot_date, piece.second_of_day = when, urgente._local(when).date(), False
            piece.save(update_fields=['scheduled_for', 'slot_date', 'second_of_day', 'updated_at'])
            piece.gallery_photos.update(chosen_for=piece.slot_date)
            Capture.objects.filter(state=Capture.State.USED, routed_to__used_in=str(piece.id)).update(
                publish_asap_expected_slot=when, publish_asap_reason='Se movió para conservar tu plazo de veto tras rehacerla')
        summary = record['summary'] or record['reason']
        dropped = set((old.review or {}).get('reasons') or []) if old.state == ActionProposal.State.DISCARDED else set()
        risks = [r for r in old.risks if not str(r).startswith(('Rehecha por un comentario', 'Líder:', 'Bloqueada por',
                                                                'Conservada como observación')) and r not in dropped]
        risks += compuertas.observation_risks((piece.verification or {}).get('observations') or [])
        if changed:
            risks.append(_clip(f'Rehecha por un comentario de {identidad.owner_name(piece.account)}: ' + summary, 500))
        new = operador.create_proposal(old.created_by, None, 'CONT-09',
            {'text': piece.final_text, 'media': imagenes.manifest(piece)}, rationale=old.rationale,
            citations=piece.citations or old.citations, risks=risks, source='agent', origin_job=old.origin_job,
            model=record['model'] or old.model, previous=old, piece=piece)
        operador._audit(None, 'editorial.reworked', piece.id, capture=str(capture.id), proposal=str(new.id),
                        previous=str(old.id), decision=record['decision'], moved=moved)
    local = when.astimezone(operador.local_tz())
    hour = f'{local:%d/%m} a las {local:%H:%M}'
    if changed:
        _notice('piece_scheduled', f'Rehicimos la pieza con tu comentario ({local:%d/%m})',
                f'{summary} Sale el {hour} si el líder la aprueba' + ('; se movió para conservar tu plazo de veto.' if moved else '.'),
                piece, f'piece_rework:{capture.id}')
        text = f'Lo aplicamos: {summary} Sale el {hour}, tras la revisión del líder.'
    else:
        text = f'El director lo tuvo en cuenta sin cambiar la pieza: {record["reason"]} Sale el {hour}.'
    return _record(capture, 'rehecha' if changed else 'sin_cambios', text, decision=record['decision'],
                   proposal=str(new.id), scheduled_for=when.isoformat(), moved=moved)


# --------------------------------------------------------------------------- redo the generic brand card (operator)
# 19/11/2026: «ayúdame a corregir las piezas que ya tienen esa infografía genérica». `operador rehacer-tarjetas` lists the
# pieces whose image is the fixed brand card and, with --confirmar, redoes each image through the rework's own path
# (cycle retoque_pieza: the old version is superseded, a new design with the same checks and fallbacks, the package
# bound again and a new proposal for the leader at the same hour). A published post cannot change its image on
# LinkedIn: it is listed and left alone.

REDO_FINDING = ('La imagen salió con la tarjeta genérica de marca: la nueva amplía el post (un dato con fuente, un caso, '
                'una comparación, los pasos o preguntas que llevan su tesis más lejos), nunca relleno.')


def brand_card(piece):
    return piece.image_kind == 'tarjeta' or (piece.image_review or {}).get('mode') == imagenes.FALLBACKS['marca']


def went_out(piece):
    """Some version of the piece was sent to LinkedIn (or is being sent): its image cannot change any more."""
    return ActionExecution.objects.filter(proposal__piece=piece).exclude(state=ActionExecution.State.FAILED).exists()


def redo_plan(account, now=None):
    """Every piece of `account` whose image is the fixed brand card, with what a redo would do: {piece, action, why,
    estimate_usd}. action: 'rehacer', 'omitir' (with why) or 'publicada' (it cannot change)."""
    now = now or timezone.now()
    margin = urgente.veto_window()
    rows = []
    for piece in EditorialPiece.objects.filter(account=account).order_by('scheduled_for'):
        if not brand_card(piece):
            continue
        kind = (piece.brief.get('image') or {}).get('kind')
        kind = kind if kind in ('infografia', 'carrusel') else 'infografia'
        row = {'piece': piece, 'action': 'rehacer', 'why': '', 'estimate_usd': imagenes.stage_estimate(kind)}
        proposal = open_proposal(piece)
        if went_out(piece):
            row.update(action='publicada', why='Ya salió en LinkedIn: no se puede cambiar su imagen', estimate_usd=Decimal(0))
        elif piece.state != EditorialPiece.State.READY:
            row.update(action='omitir', why=f'No está lista ({piece.get_state_display().lower()})')
        elif piece.scheduled_for <= now + margin:
            row.update(action='omitir', why='Demasiado cerca de su hora: no queda el plazo de veto para revisar la nueva imagen')
        elif proposal is None:
            row.update(action='omitir', why='No tiene una versión pendiente de publicar')
        elif gate_left(piece) < 1:
            row.update(action='omitir', why='Ya no le quedan revisiones del líder en su ciclo')
        if row['action'] != 'rehacer':
            row['estimate_usd'] = Decimal(0)
        rows.append(row)
    return rows


def redo_images(user, account, confirm=False, now=None):
    """The plan, and with `confirm` each image redone in turn while the AI budget covers its estimate."""
    plan = redo_plan(account, now)
    if not confirm:
        return plan
    for row in plan:
        if row['action'] != 'rehacer':
            continue
        if editorial.budget_left() < row['estimate_usd']:
            row.update(action='omitir', why='No queda presupuesto de IA para rehacerla hoy')
            continue
        try:
            row.update(redo_image(user, row['piece'], now))
        except (ValueError, orquestacion.CycleStopped) as exc:
            row.update(action='fallida', why=_clip(str(exc), 300))
    return plan


def _supersede(old, note):
    with transaction.atomic():
        proposal = ActionProposal.objects.select_for_update().get(pk=old.pk)
        if ActionExecution.objects.filter(proposal=proposal).exists() or proposal.state not in OPEN:
            return False
        proposal.state = ActionProposal.State.SUPERSEDED
        proposal.decided_at = timezone.now()
        proposal.decision_note = note
        proposal.save(update_fields=['state', 'decided_at', 'decision_note'])
        operador._audit(None, 'operator.superseded', proposal.id, reason='image_redo')
    return True


def redo_image(user, piece, now=None):
    """One brand card redone: the open version is superseded, the image designed again (with its fallbacks: the post's
    key line before the brand card), bound and proposed again at its hour. A failure after the supersede blocks the
    piece (nothing publishes a version whose image changed), like a failed rework; the lead can dismiss the block."""
    old = open_proposal(piece)
    if old is None or not _supersede(old, 'Se rehace su imagen genérica antes de publicarla'):
        return {'action': 'omitir', 'why': 'La versión ya se estaba publicando o ya no está pendiente'}
    member = miembros.member_for_account(piece.account)
    public, private = guardas.blocks(member)
    reason = _clip('Rehecha: salía con la tarjeta genérica de marca', 500)
    runtime = orquestacion.Runtime.open(CYCLE, f'imagen:{piece.id}:{old.id}', user, None,
        facts={'piece': str(piece.id), 'proposal': str(old.id), 'reason': 'image_redo'},
        plan=['imagen', 'reamarrar', 'propuesta'])
    kind = 'carrusel' if (piece.brief.get('image') or {}).get('kind') == 'carrusel' else None
    try:
        with runtime.session():
            try:
                client = imagenes.connector.ImageConnector()
                try:
                    _redesign(piece, public, private, client, [REDO_FINDING], kind=kind, reason=reason)
                except ValueError as exc:  # no design passed (or no provider): the fallbacks, the post's line first
                    piece.images.all().delete()
                    imagenes.fallback(piece, str(exc), public, private, client)
                editor_visual.bind(piece, public, private, rework=f'imagen:{old.id}')
                problems = imagenes.issues(piece, imagenes.manifest(piece))
                if problems:
                    raise ValueError('; '.join(problems))
            except ValueError as exc:
                runtime.finish({'state': 'failed', 'reason': str(exc)[:500]})
                raise
            record = {'media': imagenes.manifest(piece), 'image_kind': piece.image_kind,
                      'mode': (piece.image_review or {}).get('mode') or 'diseño'}
            runtime.finish(record)
    except (ValueError, orquestacion.CycleStopped) as exc:
        with transaction.atomic():
            locked = EditorialPiece.objects.select_for_update().get(pk=piece.pk)
            locked.state = EditorialPiece.State.BLOCKED
            locked.note = ('No se pudo rehacer su imagen genérica: ' + str(exc))[:2000]
            locked.save(update_fields=['state', 'note', 'updated_at'])
            operador._audit(None, 'editorial.image_redo_failed', piece.id, reason=str(exc)[:500])
        raise
    now = now or timezone.now()
    with transaction.atomic():
        ConnectorAccount.objects.select_for_update().get(pk=piece.account_id)  # same lock as the slot assignment
        piece = EditorialPiece.objects.select_for_update().get(pk=piece.pk)
        when, moved = _when(piece, True, now)
        if moved:
            piece.scheduled_for, piece.slot_date, piece.second_of_day = when, urgente._local(when).date(), False
            piece.save(update_fields=['scheduled_for', 'slot_date', 'second_of_day', 'updated_at'])
        risks = [r for r in old.risks if not str(r).startswith(('Imagen rehecha', 'Líder:'))]
        risks.append('Imagen rehecha: salía con la tarjeta genérica de marca')
        new = operador.create_proposal(old.created_by, None, 'CONT-09',
            {'text': piece.final_text, 'media': imagenes.manifest(piece)}, rationale=old.rationale,
            citations=piece.citations or old.citations, risks=risks, source='agent', origin_job=old.origin_job,
            model=old.model, previous=old, piece=piece)
        operador._audit(None, 'editorial.image_redone', piece.id, proposal=str(new.id), previous=str(old.id),
                        image_kind=piece.image_kind, moved=moved)
    local = when.astimezone(operador.local_tz())
    _notice('piece_scheduled', f'Rehicimos la imagen de la pieza del {local:%d/%m}',
            f'Ya no lleva la tarjeta genérica. Sale el {local:%d/%m} a las {local:%H:%M} si el líder la aprueba.',
            piece, f'image_redo:{old.id}')
    return {'action': 'rehecha', 'why': record['mode'], 'proposal': new, 'scheduled_for': when, 'moved': moved}

