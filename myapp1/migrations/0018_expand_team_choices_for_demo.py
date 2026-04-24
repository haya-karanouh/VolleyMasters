from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('myapp1', '0017_gamelineup_match_statistics'),
    ]

    operations = [
        migrations.AlterField(
            model_name='announcement',
            name='team_name',
            field=models.CharField(
                choices=[
                    ('Varsity A', 'Varsity A'),
                    ('Under 18', 'Under 18'),
                    ('JV Team', 'JV Team'),
                    ('U17-Club', 'U17-Club'),
                    ('Development Squad', 'Development Squad'),
                ],
                default='Varsity A',
                max_length=50,
            ),
        ),
        migrations.AlterField(
            model_name='practicebooking',
            name='team_name',
            field=models.CharField(
                choices=[
                    ('Varsity A', 'Varsity A'),
                    ('Under 18', 'Under 18'),
                    ('JV Team', 'JV Team'),
                    ('U17-Club', 'U17-Club'),
                    ('Development Squad', 'Development Squad'),
                ],
                max_length=50,
            ),
        ),
        migrations.AlterField(
            model_name='userprofile',
            name='team_name',
            field=models.CharField(
                blank=True,
                choices=[
                    ('Varsity A', 'Varsity A'),
                    ('Under 18', 'Under 18'),
                    ('JV Team', 'JV Team'),
                    ('U17-Club', 'U17-Club'),
                    ('Development Squad', 'Development Squad'),
                ],
                default='',
                max_length=50,
            ),
        ),
        migrations.AlterField(
            model_name='voleyplayer',
            name='team_name',
            field=models.CharField(
                choices=[
                    ('Varsity A', 'Varsity A'),
                    ('Under 18', 'Under 18'),
                    ('JV Team', 'JV Team'),
                    ('U17-Club', 'U17-Club'),
                    ('Development Squad', 'Development Squad'),
                ],
                default='Varsity A',
                max_length=50,
            ),
        ),
    ]
