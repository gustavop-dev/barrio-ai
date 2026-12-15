"""Queue a saved form or the fixed browser executor; every switch defaults off."""
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from team_backend import miembros, postulaciones
from team_backend.formularios_empleo import read_form
from team_backend.models import JobApplication, JobOffer, Resume
from team_backend.management.commands.ofertas import account

class Command(BaseCommand):
    help='Encola postulaciones <cuenta> <oferta UUID> [ruta HTML | --navegador] [--curriculum UUID].'
    def add_arguments(self,parser):
        parser.add_argument('cuenta');parser.add_argument('oferta');parser.add_argument('ruta',nargs='?')
        parser.add_argument('--navegador',action='store_true',help='Encola el navegador del canal; exige su interruptor de envío.')
        parser.add_argument('--curriculum');parser.add_argument('--captura',default='')
    def handle(self,*args,**options):
        acc=account(options['cuenta']);member=miembros.member_for_account(acc)
        if not member:raise CommandError('La cuenta necesita un miembro activo para encolar la preparación.')
        if not postulaciones.enabled(acc):raise CommandError('Postulaciones está apagado para esta cuenta.')
        try:
            offer=JobOffer.objects.get(pk=options['oferta'],account=acc)
            resume=Resume.objects.get(pk=options['curriculum'],account=acc) if options['curriculum'] else None
            if options['navegador']:
                if not postulaciones.sending_enabled(acc,offer.apply_kind or 'linkedin'):raise CommandError('El envío de postulaciones está apagado.')
                from django.db import transaction
                from team_backend.models import ConnectorAccount
                with transaction.atomic():
                    ConnectorAccount.objects.select_for_update().get(pk=acc.pk)
                    app,_=JobApplication.objects.get_or_create(account=acc,offer=offer,defaults={'channel':offer.apply_kind or 'linkedin'})
                    if app.sent_at or app.submit_attempted_at or app.state=='descartada':raise CommandError('Esta postulación ya está cerrada o tuvo un intento de envío.')
                    if resume and app.resume_id!=resume.pk:
                        app.resume=resume;app.approved_at=None;app.state='preparando'
                    app.channel=offer.apply_kind or 'linkedin';app.form=dict(app.form,browser=True);app.save()
                    job=postulaciones._enqueue_send(member.user,app)
                self.stdout.write(f'Postulación: {app.pk}; trabajo: {job.pk}.');return
            if not options['ruta']:raise CommandError('Indica la ruta HTML o --navegador.')
            page=read_form(Path(options['ruta']).read_text(encoding='utf-8'),screenshot=options['captura'])
            app,job=postulaciones.queue(member.user,offer,page,resume)
        except (OSError,ValueError,JobOffer.DoesNotExist,Resume.DoesNotExist):
            raise CommandError('Revisa la oferta, el currículum y la página HTML guardada de esta cuenta.') from None
        self.stdout.write(f'Postulación: {app.pk}; trabajo: {job.pk}.')
