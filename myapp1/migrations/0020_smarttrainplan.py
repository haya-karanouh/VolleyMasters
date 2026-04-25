from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('myapp1', '0019_match_statistics'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SmartTrainPlan',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('team_name', models.CharField(blank=True, max_length=50)),
                ('attendance_summary', models.TextField(blank=True)),
                ('performance_summary', models.TextField(blank=True)),
                ('generated_plan', models.TextField(blank=True)),
                ('saved_plan', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('player', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='smarttrain_plan', to='myapp1.voleyplayer')),
                ('updated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='smarttrain_plans', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['player__team_name', 'player__name'],
            },
        ),
    ]
