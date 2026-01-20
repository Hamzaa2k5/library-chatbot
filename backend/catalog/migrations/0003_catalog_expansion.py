from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_rename_identifier_bookcopy_barcode_alter_book_author_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="Branch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True)),
            ],
        ),
        migrations.CreateModel(
            name="LoanRule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100)),
                ("loan_period_days", models.PositiveIntegerField()),
                ("max_renewals", models.PositiveIntegerField(default=0)),
                ("notes", models.TextField(blank=True)),
            ],
        ),
        migrations.CreateModel(
            name="Subject",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True)),
            ],
        ),
        migrations.CreateModel(
            name="AuditLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(choices=[("CREATE", "Create"), ("UPDATE", "Update"), ("DELETE", "Delete"), ("LINK_COPY", "Link copy"), ("REPLACE", "Replace")], max_length=20)),
                ("target_model", models.CharField(max_length=100)),
                ("target_pk", models.CharField(max_length=100)),
                ("timestamp", models.DateTimeField(auto_now_add=True)),
                ("before", models.JSONField(blank=True, null=True)),
                ("after", models.JSONField(blank=True, null=True)),
                ("reason", models.TextField(blank=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="Shelf",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=50)),
                ("description", models.CharField(blank=True, max_length=255)),
                ("range_start", models.CharField(blank=True, max_length=50)),
                ("range_end", models.CharField(blank=True, max_length=50)),
                ("branch", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="shelves", to="catalog.branch")),
            ],
        ),
        migrations.AddField(
            model_name="book",
            name="publisher",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="book",
            name="year",
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="book",
            name="format",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="book",
            name="genre",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="book",
            name="summary",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="book",
            name="call_number",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="book",
            name="loan_rule",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="catalog.loanrule"),
        ),
        migrations.AddField(
            model_name="book",
            name="subjects",
            field=models.ManyToManyField(blank=True, related_name="books", to="catalog.subject"),
        ),
        migrations.AddField(
            model_name="book",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, null=True),
        ),
        migrations.AddField(
            model_name="book",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, null=True),
        ),
        migrations.AddField(
            model_name="bookcopy",
            name="condition",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="bookcopy",
            name="branch",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="catalog.branch"),
        ),
        migrations.AddField(
            model_name="bookcopy",
            name="shelf",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="catalog.shelf"),
        ),
        migrations.AddField(
            model_name="bookcopy",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, null=True),
        ),
        migrations.AddField(
            model_name="bookcopy",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, null=True),
        ),
        migrations.AlterField(
            model_name="bookcopy",
            name="status",
            field=models.CharField(choices=[("ON_SHELF", "On shelf"), ("LOANED", "Loaned"), ("IN_TRANSIT", "In transit"), ("LOST", "Lost"), ("REMOVED", "Removed")], default="ON_SHELF", max_length=20),
        ),
    ]
