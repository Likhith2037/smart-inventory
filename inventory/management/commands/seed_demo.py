import os

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventory.models import Location, LocationAssignment, Product, StockBalance


class Command(BaseCommand):
    help = "Create demo stock and storekeepers."

    @transaction.atomic
    def handle(self, *args, **options):
        north_password = os.environ.get("DEMO_NORTH_PASSWORD")
        south_password = os.environ.get("DEMO_SOUTH_PASSWORD")
        if not north_password or not south_password:
            raise CommandError("Set both demo password environment variables.")

        north, _ = Location.objects.get_or_create(
            code="NORTH", defaults={"name": "North"}
        )
        south, _ = Location.objects.get_or_create(
            code="SOUTH", defaults={"name": "South"}
        )
        product, _ = Product.objects.get_or_create(
            sku="NB-001", defaults={"name": "Notebook"}
        )
        balance, _ = StockBalance.objects.get_or_create(
            product=product, location=north, defaults={"quantity": 10}
        )
        group, _ = Group.objects.get_or_create(name="Storekeeper")

        User = get_user_model()
        for username, password, location in [
            ("north_storekeeper", north_password, north),
            ("south_storekeeper", south_password, south),
        ]:
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_password(password)
                user.save(update_fields=["password"])
            user.groups.add(group)
            LocationAssignment.objects.get_or_create(user=user, location=location)

        self.stdout.write(f"Demo ready at /stock/{balance.pk}/")