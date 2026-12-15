"""Import a private JSONL file into one member's employment memory; never echo its contents."""
import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from team_backend import hechos, miembros, postulaciones, preguntas
from team_backend.management.commands.ofertas import account

class Command(BaseCommand):
    help='Carga hechos confirmados de empleo desde un JSONL privado: empleo_memoria <cuenta> <ruta>.'

    def add_arguments(self,parser):
        parser.add_argument('cuenta');parser.add_argument('ruta')

    def handle(self,*args,**options):
        acc=account(options['cuenta'])
        if not postulaciones.enabled(acc):raise CommandError('Postulaciones está apagado para esta cuenta.')
        member=miembros.member_for_account(acc);rows=[];seen=set()
        try:
            with Path(options['ruta']).open(encoding='utf-8') as stream:
                for number,line in enumerate(stream,1):
                    if not line.strip():continue
                    row=json.loads(line)
                    if not isinstance(row,dict) or not all(isinstance(row.get(k),str) and row[k].strip() for k in ('id','tema','clave','texto','estado')):
                        raise ValueError()
                    key=preguntas._normal_key(row['clave'])
                    if key not in postulaciones.EMPLOYMENT_KEYS and not key.startswith('empleo.anios.'):raise ValueError()
                    if key in seen or row['estado'] not in ('confirmado','confirmed'):raise ValueError()
                    if len(row['texto'])>preguntas.MAX_ANSWER:raise ValueError()
                    seen.add(key);rows.append((key,{'texto':row['texto'],'tema':row['tema'],'uso_publico':False,'origen_id':row['id']}))
        except (OSError,ValueError,TypeError):
            raise CommandError('JSONL inválido: usa id, tema, clave de empleo, texto y estado confirmado; sin claves repetidas.') from None
        current={r['key']:r['value'] for r in hechos.latest(member)};count=0
        for key,value in rows:
            if current.get(key)==value:continue
            hechos.set_fact(member,key,value,'user:importacion-empleo','Carga inicial explícita desde JSONL privado');count+=1
        self.stdout.write(f'Hechos cargados: {count}; sin cambios: {len(rows)-count}.')
