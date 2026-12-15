from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies=[('team_backend','0066_postulaciones')]
    operations=[
        migrations.AddField(model_name='jobapplication',name='submit_attempted_at',
                            field=models.DateTimeField(null=True,blank=True,db_index=True)),
        migrations.AddField(model_name='jobapplication',name='sent_snapshot',field=models.JSONField(default=dict,blank=True)),
    ]
