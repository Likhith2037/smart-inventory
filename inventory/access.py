from rest_framework.exceptions import PermissionDenied
from .models import Location, LocationAssignment


def is_admin(user):
    return user.is_active and (user.is_superuser or user.groups.filter(name="Admin").exists())


def has_role(user, *names):
    return is_admin(user) or user.groups.filter(name__in=names).exists()


def location_ids(user):
    if is_admin(user):
        return Location.objects.values("id")
    return LocationAssignment.objects.filter(user=user).values("location_id")


def require_role(user, *names):
    if not has_role(user, *names):
        raise PermissionDenied("Your role does not allow this action.")
