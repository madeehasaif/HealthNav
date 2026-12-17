"""Adds User.is_demo + the EmailLog table. Only ADDS things: no existing row is deleted or re-written
except that the already-existing fictional demo users (@healthnav.demo, created by seed_demo) get is_demo=True."""
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

DEMO_DOMAIN = "@healthnav.demo"  # the domain seed_demo has always used


def flag_existing_demo_users(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(email__iendswith=DEMO_DOMAIN).update(is_demo=True)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='is_demo',
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name='EmailLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('event', models.CharField(db_index=True, max_length=60)),
                ('recipient', models.EmailField(blank=True, max_length=254)),
                ('subject', models.CharField(blank=True, max_length=255)),
                ('status', models.CharField(choices=[('SENT', 'Sent'), ('FAILED', 'Failed'), ('SKIPPED_DEMO', 'Skipped (demo account)')], db_index=True, default='FAILED', max_length=12)),
                ('error', models.TextField(blank=True)),
                ('dedupe_key', models.CharField(blank=True, max_length=191, null=True, unique=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='email_logs', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.RunPython(flag_existing_demo_users, migrations.RunPython.noop),
    ]
