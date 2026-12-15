"""Prepare a saved synthetic or private form through the existing paid-job queue; never open LinkedIn."""
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from team_backend import miembros, postulaciones
from team_backend.formularios_empleo import read_form
from team_backend.models import JobOffer, Resume
from team_backend.management.commands.ofertas import account

class Command(BaseCommand):
    help='Encola una página HTML guardada: postulaciones <cuenta> <oferta UUID> <ruta> [--curriculum UUID].'
    def add_arguments(self,parser):
        parser.add_argument('cuenta');parser.add_argument('oferta');parser.add_argument('ruta')
        parser.add_argument('--curriculum');parser.add_argument('--captura',default='')
    def handle(self,*args,**options):
        acc=account(options['cuenta']);member=miembros.member_for_account(acc)
        if not member:raise CommandError('La cuenta necesita un miembro activo para encolar la preparación.')
        if not postulaciones.enabled(acc):raise CommandError('Postulaciones está apagado para esta cuenta.')
        try:
            offer=JobOffer.objects.get(pk=options['oferta'],account=acc)
            resume=Resume.objects.get(pk=options['curriculum'],account=acc) if options['curriculum'] else None
            page=read_form(Path(options['ruta']).read_text(encoding='utf-8'),screenshot=options['captura'])
            app,job=postulaciones.queue(member.user,offer,page,resume)
        except (OSError,ValueError,JobOffer.DoesNotExist,Resume.DoesNotExist):
            raise CommandError('Revisa la oferta, el currículum y la página HTML guardada de esta cuenta.') from None
        self.stdout.write(f'Postulación: {app.pk}; trabajo: {job.pk}.')
