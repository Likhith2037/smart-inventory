from datetime import timedelta
from django.utils import timezone
from django.core.exceptions import ValidationError
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework.exceptions import AuthenticationFailed
from .models import AuthSession, AuditEvent
from django.db import transaction


class SessionJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        session_id = validated_token.get("sid")
        try:
            valid = session_id and AuthSession.objects.filter(
                pk=session_id, user=user, revoked=False, expires_at__gt=timezone.now()
            ).exists()
        except (ValueError, ValidationError):
            valid = False
        if not valid:
            raise AuthenticationFailed("This session has ended. Sign in again.")
        return user


from rest_framework_simplejwt.views import TokenObtainPairView


class LoginSerializer(TokenObtainPairSerializer):
    @classmethod
    @transaction.atomic
    def get_token(cls, user):
        token = super().get_token(user)
        session = AuthSession.objects.create(user=user, expires_at=timezone.now() + timedelta(days=1))
        token["sid"] = str(session.pk)
        AuditEvent.objects.create(actor=user, action="auth.login", target=str(session.pk))
        return token


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
