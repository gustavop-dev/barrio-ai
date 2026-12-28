"""Job offers by hand (team_backend/ofertas.py, docs/plan-ofertas-empleo.md):

    manage.py ofertas agregar <cuenta> "<palabras>" [--ubicacion <id> --nombre <lugar>]
    manage.py ofertas busquedas <cuenta>
    manage.py ofertas buscar <cuenta>
    manage.py ofertas listar <cuenta> [--elegibilidad apta|dudosa|no_apta]
    manage.py ofertas repasar <cuenta>

`buscar` reads LinkedIn (within OFERTAS_READ_CAPS) and only with OFERTAS_ENABLED=true; the others never do. `repasar`
judges again the saved offers still to apply to, from the text already kept (the reviewer's calls are paid)."""
import json
import uuid

from django.core.management.base import BaseCommand, CommandError

from team_backend import ofertas
from team_backend.models import ConnectorAccount, JobOffer, JobSearch


def account(value):
    """An account by its id or by its external_account_id (its name in the navegador service)."""
    try:found=ConnectorAccount.objects.filter(id=uuid.UUID(value)).first()
    except ValueError:found=ConnectorAccount.objects.filter(external_account_id=value).first()
    if not found:raise CommandError(f'No hay una cuenta {value!r}.')
    return found


class Command(BaseCommand):
    help='Ofertas de empleo: búsquedas guardadas, una ronda a mano y lo encontrado.'

    def add_arguments(self,parser):
        sub=parser.add_subparsers(dest='orden',required=True)
        add=sub.add_parser('agregar');add.add_argument('cuenta');add.add_argument('palabras')
        add.add_argument('--ubicacion',default='');add.add_argument('--nombre',default='')
        sub.add_parser('busquedas').add_argument('cuenta')
        sub.add_parser('buscar').add_argument('cuenta')
        sub.add_parser('repasar').add_argument('cuenta')
        show=sub.add_parser('listar');show.add_argument('cuenta')
        show.add_argument('--elegibilidad',choices=['apta','dudosa','no_apta'])

    def out(self,value):self.stdout.write(json.dumps(value,ensure_ascii=False,indent=2))

    def handle(self,*args,**options):
        acc=account(options['cuenta'])
        if options['orden']=='agregar':
            words=options['palabras'].strip()
            if not words:raise CommandError('Faltan las palabras de la búsqueda.')
            if options['ubicacion'] and not options['ubicacion'].isdigit():
                raise CommandError('--ubicacion es el identificador numérico de LinkedIn para el lugar.')
            search,created=JobSearch.objects.get_or_create(account=acc,keywords=words,location_id=options['ubicacion'],
                                                           defaults={'location_name':options['nombre']})
            return self.out({'busqueda':str(search),'creada':created})
        if options['orden']=='busquedas':
            return self.out([{'busqueda':str(s),'activa':s.active,'ultima':s.last_run_at and s.last_run_at.isoformat(),
                              'encontradas':s.last_found} for s in JobSearch.objects.filter(account=acc)])
        if options['orden']=='buscar':
            return self.out(ofertas.run(acc))
        if options['orden']=='repasar':
            return self.out(ofertas.recheck(acc))
        self.out([{'titulo':o.title,'empresa':o.company,'lugar':o.location,'elegibilidad':o.eligibility,'motivos':o.reasons,
                   'salario':o.salary,'postulacion':o.apply_kind,'plataforma':o.platform,'enlace':o.url}
                  for o in ofertas.board(acc,eligibility=options.get('elegibilidad'))])
