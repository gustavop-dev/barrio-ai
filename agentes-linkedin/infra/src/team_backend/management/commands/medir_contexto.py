import json
from django.core.management.base import BaseCommand, CommandError
from team_backend import medicion_contexto
from team_backend.models import EditorialPiece


class Command(BaseCommand):
    help=('Mide, sin llamar a ningún proveedor, cuántos tokens lee cada etapa editorial y de qué bloques: instrucciones, su '
          'dirección y voz, esquema, unidades del curso, memoria, historial, señales, ideas, investigación, brief, variantes... '
          'ESTIMACIÓN: tiktoken cl100k ×1,2. Por defecto, las últimas piezas preparadas de esta base; sin ninguna, un ejemplo sintético.')

    def add_arguments(self,parser):
        parser.add_argument('--pieza',action='append',default=[],help='Id de una pieza preparada (repetible)')
        parser.add_argument('--ultimas',type=int,default=2,help='Sin --pieza: cuántas piezas recientes con ciclo guardado (por defecto 2)')
        parser.add_argument('--ejemplo',action='store_true',help='Añade el ejemplo sintético (entradas fijas de muestra)')
        parser.add_argument('--memoria',action='store_true',help='El ejemplo con EDITORIAL_MEMORIA_PIEZA activa (memoria_pieza.py)')
        parser.add_argument('--json',action='store_true',help='Imprime el informe en JSON')

    def handle(self,**o):
        if o['ultimas']<0:raise CommandError('--ultimas no puede ser negativo.')
        if o['pieza']:pieces=list(EditorialPiece.objects.filter(id__in=o['pieza']))
        else:
            from team_backend.models import CycleLedger
            keys=CycleLedger.objects.filter(cycle=medicion_contexto.CYCLE).order_by('-created_at').values_list('key',flat=True)[:max(o['ultimas']*3,1)]
            pieces=list(EditorialPiece.objects.filter(id__in=list(keys)).exclude(brief={}).order_by('-created_at')[:o['ultimas']])
        if o['pieza'] and len(pieces)!=len(set(o['pieza'])):raise CommandError('Alguna pieza no existe en esta base.')
        try:report=medicion_contexto.report(pieces,example=o['ejemplo'] or o['memoria'],shared=o['memoria'])
        except ValueError as exc:raise CommandError(str(exc)) from None
        self.stdout.write(json.dumps(report,ensure_ascii=False,indent=2,default=str) if o['json'] else medicion_contexto.render(report))
