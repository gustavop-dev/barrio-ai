from django.db import migrations, models


def group_capture_photos(apps, schema_editor):
    """Photos that arrived with a capture were sent together: their group is the capture. Photos uploaded in the Galería
    before this migration keep no group (nothing recorded which ones came in one request)."""
    GalleryPhoto = apps.get_model('team_backend', 'GalleryPhoto')
    GalleryPhoto.objects.filter(upload_group=None).exclude(capture=None).update(upload_group=models.F('capture_id'))


class Migration(migrations.Migration):

    dependencies = [
        ('team_backend', '0071_envio_primer_contacto'),
    ]

    operations = [
        migrations.AddField(
            model_name='galleryphoto',
            name='description',
            field=models.TextField(blank=True, db_default='', default=''),
        ),
        migrations.AddField(
            model_name='galleryphoto',
            name='description_data',
            field=models.JSONField(blank=True, default=dict, null=True),
        ),
        migrations.AddField(
            model_name='galleryphoto',
            name='described_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='galleryphoto',
            name='description_provider',
            field=models.CharField(blank=True, db_default='', default='', max_length=20),
        ),
        migrations.AddField(
            model_name='galleryphoto',
            name='description_model',
            field=models.CharField(blank=True, db_default='', default='', max_length=60),
        ),
        migrations.AddField(
            model_name='galleryphoto',
            name='description_attempts',
            field=models.PositiveSmallIntegerField(db_default=0, default=0),
        ),
        migrations.AddField(
            model_name='galleryphoto',
            name='upload_group',
            field=models.UUIDField(blank=True, db_index=True, null=True),
        ),
        migrations.RunPython(group_capture_photos, migrations.RunPython.noop),
    ]
