from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('team_backend', '0068_push_por_app'),
    ]

    operations = [
        migrations.AddField(
            model_name='jobapplication',
            name='tracking',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
