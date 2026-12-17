from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import migrations
from django.db.models import F, Func, Q, Value

def add_postgres_constraint(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute('CREATE EXTENSION IF NOT EXISTS btree_gist')
        cursor.execute('ALTER TABLE bookings_booking ADD CONSTRAINT booking_no_overlapping_active EXCLUDE USING gist (listing_id WITH =, TSTZRANGE(start_at, end_at, \'[)\') WITH &&) WHERE (status IN (\'pending\', \'confirmed\'))')

def drop_postgres_constraint(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        with schema_editor.connection.cursor() as cursor:
            cursor.execute('ALTER TABLE bookings_booking DROP CONSTRAINT IF EXISTS booking_no_overlapping_active')

class Migration(migrations.Migration):
    dependencies = [('bookings', '0001_initial')]
    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(add_postgres_constraint, drop_postgres_constraint)],
            state_operations=[migrations.AddConstraint(
                model_name='booking',
                constraint=ExclusionConstraint(
                    name='booking_no_overlapping_active',
                    expressions=[
                        ('listing', RangeOperators.EQUAL),
                        (Func(F('start_at'), F('end_at'), Value('[)'), function='TSTZRANGE', output_field=DateTimeRangeField()), RangeOperators.OVERLAPS),
                    ],
                    condition=Q(status__in=['pending', 'confirmed']),
                ),
            )],
        ),
    ]
