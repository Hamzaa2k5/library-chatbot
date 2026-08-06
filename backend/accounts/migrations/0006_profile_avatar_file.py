from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0005_systemsetting"),
    ]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="avatar_file",
            field=models.FileField(blank=True, null=True, upload_to="avatars/"),
        ),
    ]
