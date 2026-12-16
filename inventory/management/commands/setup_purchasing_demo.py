import os
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventory.models import Location, LocationAssignment


class Command(BaseCommand):
    help = "Set up the North manager and vendor accounts for a purchasing demo."

    def add_arguments(self, parser):
        parser.add_argument("--no-input", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            north = Location.objects.get(code="NORTH")
        except Location.DoesNotExist as exc:
            raise CommandError("Create the North location before setting up purchasing.") from exc

        users = get_user_model().objects
        for username, role, key in (
            ("north_manager", "Manager", "DEMO_MANAGER_PASSWORD"),
            ("north_vendor", "Vendor", "DEMO_VENDOR_PASSWORD"),
        ):
            user, created = users.get_or_create(username=username)
            if created:
                password = os.environ.get(key)
                if not password and not options["no_input"]:
                    password = getpass(f"Password for {username}: ")
                if not password or len(password) < 12:
                    raise CommandError(f"Set a password of at least 12 characters for {username}.")
                user.set_password(password)
                user.save(update_fields=["password"])
            group, _ = Group.objects.get_or_create(name=role)
            user.groups.add(group)
            LocationAssignment.objects.get_or_create(user=user, location=north)
            self.stdout.write(f"{username} is assigned to North as {role}.")
