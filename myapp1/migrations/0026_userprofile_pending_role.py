from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('myapp1', '0025_payment'),
    ]

    operations = [
        migrations.AlterField(
            model_name='userprofile',
            name='role',
            field=models.CharField(
                choices=[
                    ('Pending', 'Pending'),
                    ('Player', 'Player'),
                    ('Parent', 'Parent'),
                    ('Coach', 'Coach'),
                    ('Admin', 'Admin'),
                ],
                default='Pending',
                max_length=20,
            ),
        ),
    ]
