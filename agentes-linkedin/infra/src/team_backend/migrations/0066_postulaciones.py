import django.db.models.deletion
import django.utils.timezone
import team_backend.models
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies=[('team_backend','0065_ofertas_salario')]
    operations=[
        migrations.CreateModel(name='Resume',fields=[
            ('id',models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),
            ('file',models.FileField(max_length=200,upload_to=team_backend.models.resume_path)),
            ('name',models.CharField(max_length=200)),
            ('language',models.CharField(default='es',max_length=20)),
            ('target_roles',models.JSONField(blank=True,default=list)),
            ('uploaded_to_linkedin',models.BooleanField(default=False)),
            ('created_at',models.DateTimeField(default=django.utils.timezone.now)),
            ('account',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='resumes',to='team_backend.connectoraccount')),
            ('member',models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='resumes',to='team_backend.member')),
        ],options={'ordering':['-created_at']}),
        migrations.CreateModel(name='JobApplication',fields=[
            ('id',models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),
            ('state',models.CharField(choices=[('preparando','Preparando'),('esperando_miembro','Esperando tu respuesta'),
                ('lista','Lista'),('enviada','Enviada'),('respondieron','Respondieron'),('entrevista','Entrevista'),
                ('oferta','Oferta'),('rechazada','Rechazada'),('descartada','Descartada')],db_index=True,default='preparando',max_length=20)),
            ('channel',models.CharField(choices=[('linkedin','LinkedIn'),('externa','Externa')],default='linkedin',max_length=10)),
            ('answers',models.JSONField(blank=True,default=list)),
            ('pending_questions',models.JSONField(blank=True,default=list)),
            ('form',models.JSONField(blank=True,default=dict)),
            ('stop_reason',models.TextField(blank=True)),
            ('created_at',models.DateTimeField(default=django.utils.timezone.now)),
            ('updated_at',models.DateTimeField(auto_now=True)),
            ('approved_at',models.DateTimeField(blank=True,null=True)),
            ('sent_at',models.DateTimeField(blank=True,null=True)),
            ('account',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='job_applications',to='team_backend.connectoraccount')),
            ('offer',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='applications',to='team_backend.joboffer')),
            ('resume',models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='applications',to='team_backend.resume')),
        ],options={'ordering':['-updated_at'],'constraints':[models.UniqueConstraint(fields=('account','offer'),name='unique_application_per_offer')]}),
        migrations.CreateModel(name='Interview',fields=[
            ('id',models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),
            ('when',models.DateTimeField()),('stage',models.CharField(blank=True,max_length=120)),
            ('with_whom',models.CharField(blank=True,max_length=200)),('notes',models.TextField(blank=True)),
            ('outcome',models.TextField(blank=True)),('created_at',models.DateTimeField(default=django.utils.timezone.now)),
            ('application',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='interviews',to='team_backend.jobapplication')),
        ],options={'ordering':['when']}),
    ]
