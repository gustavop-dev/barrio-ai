from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('team_backend', '0070_pregunta_opinion'),
    ]

    operations = [
        migrations.AddField(
            model_name='buyerdraft',
            name='delivery',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
