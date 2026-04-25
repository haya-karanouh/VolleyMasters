from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('myapp1', '0020_smarttrainplan'),
    ]

    operations = [
        migrations.AddField(
            model_name='smarttrainplan',
            name='analysis_date',
            field=models.DateField(blank=True, null=True),
        ),
    ]
