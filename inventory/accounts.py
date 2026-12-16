from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from .access import require_role
from .models import AuthSession, AuditEvent, Location, LocationAssignment, Notification


class ResetRequest(serializers.Serializer):
    email = serializers.EmailField()


class ResetConfirm(serializers.Serializer):
    uid = serializers.CharField(max_length=100)
    token = serializers.CharField(max_length=200)
    password = serializers.CharField(max_length=128, write_only=True)


def check_password(password, user):
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": exc.messages}) from exc


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request):
    if request.auth:
        AuthSession.objects.filter(pk=request.auth.get("sid"), user=request.user).update(revoked=True)
    return Response({"detail": "Signed out."})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    from .access import is_admin
    return Response({
        "username": request.user.username,
        "roles": list(request.user.groups.values_list("name", flat=True)),
        "admin": is_admin(request.user),
    })


@api_view(["POST"])
@permission_classes([AllowAny])
def reset_request(request):
    serializer = ResetRequest(data=request.data)
    serializer.is_valid(raise_exception=True)
    for user in get_user_model().objects.filter(email__iexact=serializer.validated_data["email"], is_active=True):
        if not user.has_usable_password():
            continue
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        from django.conf import settings
        url = f"{settings.PUBLIC_BASE_URL}/reset-password/?uid={uid}&token={token}"
        Notification.objects.get_or_create(
            key=f"reset:{user.pk}:{token}",
            defaults={"recipient": user.email, "subject": "Reset your inventory password",
                      "body": f"Use this single-use link within one hour: {url}"},
        )
    return Response({"detail": "If the account is eligible, a reset email will be sent."})


@api_view(["POST"])
@permission_classes([AllowAny])
@transaction.atomic
def reset_confirm(request):
    serializer = ResetConfirm(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    try:
        user_id = urlsafe_base64_decode(data["uid"]).decode()
        user = get_user_model().objects.select_for_update().get(pk=int(user_id), is_active=True)
    except (ValueError, TypeError, OverflowError, UnicodeError, get_user_model().DoesNotExist):
        raise serializers.ValidationError({"detail": "Invalid or expired reset link."})
    if not default_token_generator.check_token(user, data["token"]):
        raise serializers.ValidationError({"detail": "Invalid or expired reset link."})
    check_password(data["password"], user)
    user.set_password(data["password"])
    user.save(update_fields=["password"])
    AuthSession.objects.filter(user=user).update(revoked=True)
    AuditEvent.objects.create(actor=user, action="password.reset", target=str(user.pk))
    return Response({"detail": "Password changed. Sign in again."})


class UserInput(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(max_length=128, write_only=True, required=False)
    roles = serializers.ListField(child=serializers.ChoiceField(
        choices=["Admin", "Manager", "Storekeeper", "Vendor"]), allow_empty=False)
    locations = serializers.ListField(child=serializers.IntegerField(min_value=1))
    active = serializers.BooleanField(default=True)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def users(request):
    require_role(request.user, "Admin")
    if request.method == "GET":
        return Response({
            "users": [{"id": u.pk, "username": u.username, "email": u.email,
                       "is_active": u.is_active, "admin": u.is_superuser,
                       "roles": [g.name for g in u.groups.all()],
                       "locations": [a.location_id for a in u.locationassignment_set.all()]}
                      for u in get_user_model().objects.prefetch_related("groups", "locationassignment_set").order_by("username")],
            "locations": list(Location.objects.order_by("code").values("id", "code")),
        })
    serializer = UserInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    user, created = get_user_model().objects.select_for_update().get_or_create(username=data["username"])
    if user.pk == request.user.pk and ("Admin" not in data["roles"] or not data["active"]):
        raise serializers.ValidationError({"detail": "Keep your own administrator access active."})
    if created and not data.get("password"):
        raise serializers.ValidationError({"password": "Required for a new account."})
    locations = list(Location.objects.filter(pk__in=data["locations"]))
    if len(locations) != len(set(data["locations"])):
        raise serializers.ValidationError({"locations": "Unknown location."})
    if data.get("password"):
        check_password(data["password"], user)
        user.set_password(data["password"])
    user.email, user.is_active = data["email"], data["active"]
    user.save()
    user.groups.set([Group.objects.get_or_create(name=name)[0] for name in data["roles"]])
    LocationAssignment.objects.filter(user=user).delete()
    LocationAssignment.objects.bulk_create([LocationAssignment(user=user, location=location) for location in locations])
    AuthSession.objects.filter(user=user).update(revoked=True)
    AuditEvent.objects.create(actor=request.user, action="account.configure", target=str(user.pk))
    return Response({"id": user.pk, "username": user.username}, status=201 if created else 200)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def audit_log(request):
    require_role(request.user, "Admin")
    from rest_framework.pagination import PageNumberPagination
    pagination = PageNumberPagination()
    pagination.page_size = 50
    events = AuditEvent.objects.order_by("-pk")
    page = pagination.paginate_queryset(events, request)
    return pagination.get_paginated_response([{
        "id": e.pk, "actor_id": e.actor_id, "action": e.action,
        "target": e.target, "outcome": e.outcome, "created_at": e.created_at,
        "request_id": e.request_id,
    } for e in page])
