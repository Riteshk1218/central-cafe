from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.utils import audit

from .serializers import ChangePasswordSerializer, LoginSerializer, RegisterSerializer, UserSerializer, tokens_for


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        s = LoginSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        user = s.validated_data["user"]
        from django.contrib.auth.models import update_last_login

        update_last_login(None, user)
        audit(request, "auth.login", "user", user.pk, user=user)
        return Response({**tokens_for(user), "user": UserSerializer(user).data})


class RegisterView(APIView):
    """Cafe owner self-registration: creates the user, the cafe and a free trial."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user, cafe = s.save()
        audit(request, "cafe.registered", "cafe", cafe.pk, f"{cafe.name} registered", user=user, cafe=cafe)
        from apps.notifications.services import notify_platform_admins

        notify_platform_admins("cafe_registered", f"New cafe registered: {cafe.name}",
                               f"{user.full_name} registered {cafe.name} ({cafe.slug}). Trial started.",
                               cafe=cafe, link=f"/admin/cafes/{cafe.id}")
        return Response({**tokens_for(user), "user": UserSerializer(user).data, "cafe": {"slug": cafe.slug, "name": cafe.name}},
                        status=status.HTTP_201_CREATED)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        s = UserSerializer(request.user, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class ChangePasswordView(APIView):
    def post(self, request):
        s = ChangePasswordSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        request.user.set_password(s.validated_data["new_password"])
        request.user.save()
        audit(request, "auth.password_changed", "user", request.user.pk)
        return Response({"detail": "Password changed."})


class SlugCheckView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        from django.conf import settings

        from apps.tenants.models import Cafe

        slug = (request.query_params.get("slug") or "").strip().lower()
        ok = bool(slug) and slug not in settings.RESERVED_SLUGS and not Cafe.objects.filter(slug=slug).exists()
        return Response({"slug": slug, "available": ok})
