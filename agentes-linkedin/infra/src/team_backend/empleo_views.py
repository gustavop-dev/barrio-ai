"""Employment API: office authentication, account ownership and private files; all routes default off."""
from collections import Counter
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from . import alcance, ofertas, postulaciones, postulaciones_externas
from .capturas_views import AnyAccept, _limit_body, serve
from .jobs import audit
from .models import Interview, JobApplication, JobOffer, Resume
from .operador_views import human_session, valid
from .permissions import require


def offer_payload(o):
    return {'id':str(o.pk),'cuenta':str(o.account_id),'titulo':o.title,'empresa':o.company,'ubicacion':o.location,
            'enlace':o.url,'descripcion':o.description,'modalidad':o.workplace,'salario':o.salary,
            'salario_minimo':o.pay_low,'salario_maximo':o.pay_high,'idioma':o.language,'elegibilidad':o.eligibility,
            'motivos':o.reasons,'estado':o.status,'canal':o.apply_kind,'enlace_postulacion':o.apply_url,
            'plataforma':o.platform,'vista_por_primera_vez':o.first_seen_at,'publicada_en':o.listed_at}


def resume_payload(r):
    return {'id':str(r.pk),'cuenta':str(r.account_id),'nombre':r.name,'idioma':r.language,'cargos':r.target_roles,
            'en_linkedin':r.uploaded_to_linkedin,'creado_en':r.created_at,'archivo':f'/api/v1/empleo/curriculums/{r.pk}/archivo'}


# `etapa`: a stage the member names himself (a technical test, a second round), shown in place of the built-in one.
TRACKING=('salario_conversado','proximo_paso','notas','etapa')
# Once an application is out, the member moves it along themselves: the team only knows what LinkedIn tells it.
OUT=('enviada','respondieron','entrevista','oferta','rechazada')

def application_payload(a):
    return {'id':str(a.pk),'cuenta':str(a.account_id),'oferta':offer_payload(a.offer),'estado':a.state,'canal':a.channel,
            'curriculum':resume_payload(a.resume) if a.resume_id else None,
            'respuestas':[{'pregunta':x['question'],'texto':x.get('text',''),'tipo':x.get('kind',''),
                           'respuesta':x['answer'],'fuente':x['source'],'certeza':x['certainty']} for x in a.answers],
            'preguntas_pendientes':a.pending_questions,'motivo_parada':a.stop_reason,'creada_en':a.created_at,
            'actualizada_en':a.updated_at,'aprobada_en':a.approved_at,'enviada_en':a.sent_at,
            'intento_envio_en':a.submit_attempted_at,
            # 02's tracking sheet: what the member notes about the process once it is out.
            'seguimiento':{k:a.tracking.get(k,'') for k in TRACKING},
            # A site with a human check: the form is filled and left open for the member to verify and send.
            'pide_verificacion':bool(a.form.get('external_captcha')),
            'verificacion':{'hasta':postulaciones_externas.view(a),'enlace':VIEW_PAGE} if postulaciones_externas.view(a) else None,
            'envio':{k:v for k,v in a.sent_snapshot.items() if k!='curriculum'} | (
                {'curriculum':{k:v for k,v in a.sent_snapshot['curriculum'].items() if k!='archivo'}} if a.sent_snapshot.get('curriculum') else {})}


# The remote view (noVNC) of the external service, behind the proxy's forward_auth (ViewAllowed below).
VIEW_PAGE='/verificar/vnc.html?autoconnect=1&resize=scale&reconnect=1&path=verificar/websockify'


def interview_payload(i):
    return {'id':str(i.pk),'postulacion':str(i.application_id),'cuando':i.when,'etapa':i.stage,
            'con_quien':i.with_whom,'notas':i.notes,'resultado':i.outcome,'creada_en':i.created_at}


class EmploymentView(APIView):
    def initial(self,request,*args,**kwargs):
        super().initial(request,*args,**kwargs)
        if not postulaciones.enabled():raise NotFound('Postulaciones está apagado.')
        require(request.user,'operate_linkedin')
        human_session(request)
        self.accounts=postulaciones.active_accounts(alcance.accounts(alcance.miembro(request)))
        if request.method not in ('GET','HEAD','OPTIONS'):require(request.user,'approve_actions')

    def rows(self,model):
        path='application__account' if model is Interview else 'account'
        return alcance.de(model.objects.all(),alcance.miembro(self.request)).filter(**{path+'__in':self.accounts})

    def one(self,model,pk):
        row=self.rows(model).filter(pk=pk).first()
        if row is None:raise NotFound()
        return row

    def account(self,pk=None):
        """The named account of the member; unnamed, their only one (a member with several must say which)."""
        if pk is None:
            rows=list(self.accounts[:2])
            if len(rows)!=1:raise ValidationError({'cuenta':'Indica la cuenta.'})
            return rows[0]
        row=self.accounts.filter(pk=pk).first()
        if row is None:raise NotFound()
        return row


class Offers(EmploymentView):
    def get(self,request):
        rows=postulaciones.visible_offers(self.rows(JobOffer))
        for name,field,choices in [('elegibilidad','eligibility',JobOffer.Eligibility.values),('estado','status',JobOffer.Status.values)]:
            value=request.query_params.get(name)
            if value is not None:
                if value not in choices:raise ValidationError({name:'Filtro inválido.'})
                rows=rows.filter(**{field:value})
        return Response({'ofertas':[offer_payload(o) for o in sorted(rows,key=ofertas.rank)]})


class OfferInput(serializers.Serializer):
    decision=serializers.ChoiceField(choices=['guardar','descartar','postulada'])
    curriculum=serializers.UUIDField(required=False,allow_null=True)
    canal=serializers.ChoiceField(choices=['linkedin','externa'],required=False)

class OfferDecision(EmploymentView):
    def post(self,request,oid):
        data=valid(OfferInput,request);offer=self.one(JobOffer,oid)
        resume=self.one(Resume,data['curriculum']) if data.get('curriculum') else None
        if resume and resume.account_id!=offer.account_id:raise ValidationError('El currículum debe ser de la cuenta de la oferta.')
        offer,app=postulaciones.offer_decision(request.user,offer,data['decision'],resume,data.get('canal'))
        return Response({'oferta':offer_payload(offer),'postulacion':application_payload(app) if app else None})


class Applications(EmploymentView):
    def get(self,request):
        rows=self.rows(JobApplication).select_related('offer','resume')
        state=request.query_params.get('estado')
        if state:
            if state not in JobApplication.State.values:raise ValidationError({'estado':'Filtro inválido.'})
            rows=rows.filter(state=state)
        return Response({'postulaciones':[application_payload(postulaciones_externas.refresh(a,request.user)) for a in rows]})

class ApplicationDetail(EmploymentView):
    def get(self,request,aid):
        return Response(application_payload(postulaciones_externas.refresh(self.one(JobApplication,aid),request.user)))

class ViewInput(serializers.Serializer):
    accion=serializers.ChoiceField(choices=['abrir','cancelar'])

class ApplicationView(EmploymentView):
    def post(self,request,aid):
        data=valid(ViewInput,request)
        return Response(application_payload(postulaciones_externas.view_action(request.user,self.one(JobApplication,aid),data['accion'])))

class ViewAllowed(EmploymentView):
    """The proxy asks before passing anything to the remote view: only the member's own session, and only while one of
    their applications has its view open. The answer carries the key the service checks; the browser never sees it."""
    def get(self,request):
        from . import externo_client
        now=timezone.now()
        app=next((a for a in self.rows(JobApplication).filter(state='lista',form__has_key='external_view')
                  if (postulaciones_externas.view(a) or now)>now),None)
        if app is None:raise NotFound()
        response=Response(status=200);response['X-Pantalla-Clave']=externo_client.Client().view_key(str(app.pk))
        response['Cache-Control']='no-store'
        return response

class TrackingInput(serializers.Serializer):
    salario_conversado=serializers.CharField(max_length=100,required=False,allow_blank=True)
    proximo_paso=serializers.CharField(max_length=200,required=False,allow_blank=True)
    notas=serializers.CharField(max_length=4000,required=False,allow_blank=True)
    etapa=serializers.CharField(max_length=60,required=False,allow_blank=True)
    estado=serializers.ChoiceField(choices=OUT,required=False)

class ApplicationTracking(EmploymentView):
    """POST /api/v1/empleo/postulaciones/<id>/seguimiento: the member's own notes on an application (any of the three texts)
    and, once it is out, the stage it is in. Only what is sent changes."""
    def post(self,request,aid):
        data=valid(TrackingInput,request);self.one(JobApplication,aid)
        with transaction.atomic():
            app=JobApplication.objects.select_for_update().get(pk=aid);fields=['updated_at']
            if 'estado' in data and data['estado']!=app.state:
                if app.state not in OUT:raise ValidationError({'estado':'Esta postulación aún no ha salido.'})
                app.state=data['estado'];fields.append('state')
            notes={k:data[k].strip() for k in TRACKING if k in data}
            if notes:app.tracking={**app.tracking,**notes};fields.append('tracking')
            app.save(update_fields=fields)
        audit(request.user,'employment.tracking_changed',app.pk)
        return Response(application_payload(app))

class ApplicationInput(serializers.Serializer):
    decision=serializers.ChoiceField(choices=['aprobar','descartar'])

class ApplicationDecision(EmploymentView):
    def post(self,request,aid):
        data=valid(ApplicationInput,request)
        return Response(application_payload(postulaciones.application_decision(request.user,self.one(JobApplication,aid),data['decision'])))


class ResumeInput(serializers.Serializer):
    cuenta=serializers.UUIDField(required=False)  # a member with a single account need not name it
    nombre=serializers.CharField(max_length=200)
    idioma=serializers.CharField(max_length=20,default='es')
    cargos=serializers.JSONField(default=list)
    en_linkedin=serializers.BooleanField(default=False)

    def validate_cargos(self,value):
        if not isinstance(value,list) or len(value)>20 or any(not isinstance(x,str) or not x.strip() or len(x)>120 for x in value):
            raise serializers.ValidationError('Usa una lista de hasta 20 cargos de hasta 120 caracteres.')
        return value

class Resumes(EmploymentView):
    parser_classes=[MultiPartParser,FormParser]
    def get(self,request):return Response({'curriculums':[resume_payload(r) for r in self.rows(Resume)]})
    def post(self,request):
        _limit_body(request,postulaciones.MAX_RESUME_BYTES+65536)
        data=valid(ResumeInput,request);upload=request.FILES.get('archivo')
        if upload is None:raise ValidationError({'archivo':'Falta el archivo del currículum.'})
        try:row=postulaciones.add_resume(self.account(data.get('cuenta')),upload,data['nombre'],data['idioma'],data['cargos'],data['en_linkedin'])
        except ValueError as exc:raise ValidationError({'archivo':str(exc)}) from None
        audit(request.user,'employment.resume_added',row.pk)
        return Response(resume_payload(row),status=201)

class ResumeFile(EmploymentView):
    content_negotiation_class=AnyAccept
    def get(self,request,rid):
        row=self.one(Resume,rid);ext='.'+row.file.name.rsplit('.',1)[-1]
        response=serve(request,row.file,postulaciones.RESUME_TYPES[ext])
        response['Content-Disposition']='attachment';response['Cache-Control']='private, no-store'
        return response


class InterviewInput(serializers.Serializer):
    postulacion=serializers.UUIDField()
    cuando=serializers.DateTimeField()
    etapa=serializers.CharField(max_length=120,required=False,allow_blank=True,default='')
    con_quien=serializers.CharField(max_length=200,required=False,allow_blank=True,default='')
    notas=serializers.CharField(max_length=10000,required=False,allow_blank=True,default='')
    resultado=serializers.CharField(max_length=10000,required=False,allow_blank=True,default='')

class Interviews(EmploymentView):
    def get(self,request):return Response({'entrevistas':[interview_payload(i) for i in self.rows(Interview)]})
    def post(self,request):
        data=valid(InterviewInput,request);app=self.one(JobApplication,data['postulacion'])
        with transaction.atomic():
            app=JobApplication.objects.select_for_update().get(pk=app.pk)
            if app.state not in ('enviada','respondieron','entrevista'):raise ValidationError('Registra primero una postulación enviada.')
            row=Interview.objects.create(application=app,when=data['cuando'],stage=data['etapa'],with_whom=data['con_quien'],
                                         notes=data['notas'],outcome=data['resultado'])
            app.state='entrevista';app.save(update_fields=['state','updated_at'])
        audit(request.user,'employment.interview_added',row.pk)
        return Response(interview_payload(row),status=201)


class Summary(EmploymentView):
    def get(self,request):
        offers=postulaciones.visible_offers(self.rows(JobOffer));apps=self.rows(JobApplication)
        questions={qid for app in apps.filter(state='esperando_miembro') for qid in app.pending_questions}
        return Response({'ofertas':dict(Counter(offers.values_list('eligibility',flat=True))),
                         'ofertas_por_estado':dict(Counter(offers.values_list('status',flat=True))),
                         'postulaciones':dict(Counter(apps.values_list('state',flat=True))),
                         'preguntas_pendientes':len(questions),
                         'por_aprobar':apps.filter(state='lista',approved_at__isnull=True).count(),'curriculums':self.rows(Resume).count(),
                         'entrevistas_proximas':self.rows(Interview).filter(when__gte=timezone.now()).count()})
