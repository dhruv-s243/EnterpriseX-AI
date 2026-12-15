from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import ROLE_CAPABILITIES, Role
from .permissions import IsAdminRole, IsEmployeeOrAbove
from .serializers import (
    AdminUserCreateSerializer,
    AdminUserUpdateSerializer,
    ChangePasswordSerializer,
    EnterpriseTokenObtainPairSerializer,
    LogoutSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    UserPublicSerializer,
)

User = get_user_model()


class RegisterView(generics.CreateAPIView):
    """Public registration endpoint creating an Employee user and returning JWT tokens."""

    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer
    throttle_scope = "auth"

    @extend_schema(responses={201: UserPublicSerializer})
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = EnterpriseTokenObtainPairSerializer.get_token(user)
        return Response(
            {
                "user": UserPublicSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    """JWT login endpoint returning access/refresh tokens and user profile."""

    permission_classes = [AllowAny]
    serializer_class = EnterpriseTokenObtainPairSerializer
    throttle_scope = "auth"


class RefreshTokenView(TokenRefreshView):
    """JWT refresh endpoint rotating refresh tokens."""

    permission_classes = [AllowAny]
    throttle_scope = "auth"


class LogoutView(APIView):
    """Blacklists the supplied refresh token to terminate the session."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(request=LogoutSerializer, responses={200: dict})
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class MeView(generics.RetrieveUpdateAPIView):
    """Retrieve or update the currently authenticated user's profile."""

    permission_classes = [IsEmployeeOrAbove]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ProfileUpdateSerializer
        return UserPublicSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserPublicSerializer(instance).data, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    """Allows an authenticated user to change their own password."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(request=ChangePasswordSerializer, responses={200: dict})
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return Response({"detail": "Password updated successfully."}, status=status.HTTP_200_OK)


class RoleSummaryView(APIView):
    """Returns RBAC role definitions and the current user's effective capabilities."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response(
            {
                "current_role": request.user.role,
                "capabilities": request.user.get_capabilities(),
                "roles": [
                    {
                        "value": choice.value,
                        "label": choice.label,
                        "capabilities": ROLE_CAPABILITIES.get(choice.value, []),
                    }
                    for choice in Role
                ],
            }
        )


class UserManagementViewSet(viewsets.ModelViewSet):
    """Admin-only CRUD management for enterprise users and role assignments."""

    queryset = User.objects.select_related("plant", "department").all()
    permission_classes = [IsAdminRole]
    filterset_fields = ["role", "is_active", "plant", "department"]
    search_fields = ["email", "full_name", "job_title"]
    ordering_fields = ["created_at", "email", "full_name", "role"]
    ordering = ["-created_at"]

    def get_serializer_class(self):
        if self.action == "create":
            return AdminUserCreateSerializer
        if self.action in ("update", "partial_update"):
            return AdminUserUpdateSerializer
        return UserPublicSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserPublicSerializer(user).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserPublicSerializer(user).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        user = self.get_object()
        if user.id == request.user.id:
            return Response(
                {"detail": "Admins cannot deactivate their own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.is_active = False
        user.save(update_fields=["is_active", "updated_at"])
        return Response(UserPublicSerializer(user).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        user = self.get_object()
        user.is_active = True
        user.save(update_fields=["is_active", "updated_at"])
        return Response(UserPublicSerializer(user).data, status=status.HTTP_200_OK)
