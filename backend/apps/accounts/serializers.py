from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken, TokenError

from .models import Role

User = get_user_model()


class UserPublicSerializer(serializers.ModelSerializer):
    """Read serializer exposing safe enterprise user profile details."""

    plant_name = serializers.CharField(source="plant.name", read_only=True, default=None)
    department_name = serializers.CharField(
        source="department.name", read_only=True, default=None
    )
    capabilities = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "job_title",
            "plant",
            "plant_name",
            "department",
            "department_name",
            "is_active",
            "capabilities",
            "last_login",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_capabilities(self, obj: User) -> list[str]:
        return obj.get_capabilities()


class RegisterSerializer(serializers.ModelSerializer):
    """
    Public self-registration serializer.
    Enforces EMPLOYEE role to prevent privilege escalation on signup.
    """

    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})
    password_confirm = serializers.CharField(
        write_only=True, min_length=8, style={"input_type": "password"}
    )

    class Meta:
        model = User
        fields = ["email", "full_name", "job_title", "password", "password_confirm"]

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate(self, attrs: dict) -> dict:
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        candidate = User(
            email=attrs.get("email", ""),
            full_name=attrs.get("full_name", ""),
        )
        validate_password(attrs["password"], user=candidate)
        return attrs

    def create(self, validated_data: dict) -> User:
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")
        return User.objects.create_user(
            password=password,
            role=Role.EMPLOYEE,
            **validated_data,
        )


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """Allows an authenticated user to update non-privileged profile fields."""

    class Meta:
        model = User
        fields = ["full_name", "job_title"]


class ChangePasswordSerializer(serializers.Serializer):
    """Validates current password and sets a strong new password."""

    old_password = serializers.CharField(write_only=True, style={"input_type": "password"})
    new_password = serializers.CharField(
        write_only=True, min_length=8, style={"input_type": "password"}
    )
    new_password_confirm = serializers.CharField(
        write_only=True, min_length=8, style={"input_type": "password"}
    )

    def validate_old_password(self, value: str) -> str:
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": "New passwords do not match."}
            )
        validate_password(attrs["new_password"], user=self.context["request"].user)
        return attrs


class AdminUserCreateSerializer(serializers.ModelSerializer):
    """Admin serializer to provision users with explicit role and org assignment."""

    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "job_title",
            "plant",
            "department",
            "is_active",
            "password",
        ]
        read_only_fields = ["id"]

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate(self, attrs: dict) -> dict:
        plant = attrs.get("plant")
        department = attrs.get("department")
        if department and plant and department.plant_id != plant.id:
            raise serializers.ValidationError(
                {"department": "Department must belong to the selected plant."}
            )
        if department and not plant:
            attrs["plant"] = department.plant
        candidate = User(
            email=attrs.get("email", ""),
            full_name=attrs.get("full_name", ""),
        )
        validate_password(attrs["password"], user=candidate)
        return attrs

    def create(self, validated_data: dict) -> User:
        password = validated_data.pop("password")
        role = validated_data.get("role", Role.EMPLOYEE)
        validated_data["is_staff"] = role == Role.ADMIN
        return User.objects.create_user(password=password, **validated_data)


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    """Admin serializer to update role, plant/department scope, and active state."""

    class Meta:
        model = User
        fields = ["full_name", "role", "job_title", "plant", "department", "is_active"]

    def validate(self, attrs: dict) -> dict:
        instance = self.instance
        plant = attrs.get("plant", instance.plant if instance else None)
        department = attrs.get("department", instance.department if instance else None)
        if department and plant and department.plant_id != plant.id:
            raise serializers.ValidationError(
                {"department": "Department must belong to the selected plant."}
            )
        if department and not plant:
            attrs["plant"] = department.plant
        request = self.context.get("request")
        if request and instance and request.user.id == instance.id:
            if attrs.get("is_active") is False:
                raise serializers.ValidationError(
                    {"is_active": "Admins cannot deactivate their own account."}
                )
            if "role" in attrs and attrs["role"] != Role.ADMIN:
                raise serializers.ValidationError(
                    {"role": "Admins cannot demote their own role."}
                )
        return attrs

    def update(self, instance: User, validated_data: dict) -> User:
        role = validated_data.get("role", instance.role)
        instance.is_staff = role == Role.ADMIN or instance.is_superuser
        return super().update(instance, validated_data)


class EnterpriseTokenObtainPairSerializer(TokenObtainPairSerializer):
    """JWT serializer embedding enterprise claims and returning user metadata."""

    @classmethod
    def get_token(cls, user: User):
        token = super().get_token(user)
        token["email"] = user.email
        token["role"] = user.role
        token["full_name"] = user.full_name
        return token

    def validate(self, attrs: dict) -> dict:
        if self.username_field in attrs and isinstance(attrs[self.username_field], str):
            attrs[self.username_field] = attrs[self.username_field].strip().lower()
        data = super().validate(attrs)
        data["user"] = UserPublicSerializer(self.user).data
        return data


class LogoutSerializer(serializers.Serializer):
    """Validates and blacklists a refresh token on logout."""

    refresh = serializers.CharField()

    def save(self, **kwargs) -> None:
        try:
            token = RefreshToken(self.validated_data["refresh"])
            token.blacklist()
        except TokenError as exc:
            raise serializers.ValidationError({"refresh": "Invalid or expired refresh token."}) from exc
