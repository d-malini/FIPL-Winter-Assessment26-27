from rest_framework import serializers

from .models import CustomUser, UserRole


def role_dashboard_url(role: str) -> str:
    return {
        UserRole.CLIENT: "/dashboard/client/",
        UserRole.SUPPORT: "/dashboard/support/",
        UserRole.FUNCTIONAL: "/dashboard/functional/",
        UserRole.DEVELOPER: "/dashboard/developer/",
        UserRole.ADMIN: "/dashboard/admin/",
    }.get(role, "/dashboard/client/")


class UserSerializer(serializers.ModelSerializer):
    display_name = serializers.ReadOnlyField()
    role_code = serializers.ReadOnlyField()
    redirect_url = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "display_name",
            "role",
            "role_code",
            "department",
            "client_code",
            "developer_code",
            "phone",
            "is_active",
            "created_at",
            "redirect_url",
        ]
        read_only_fields = ["id", "created_at", "display_name", "role_code", "redirect_url"]

    def get_redirect_url(self, obj: CustomUser) -> str:
        return role_dashboard_url(obj.role)


class UserSummarySerializer(serializers.ModelSerializer):
    """Minimal user info for assignment dropdowns and ticket metadata."""
    display_name = serializers.ReadOnlyField()
    role_code = serializers.ReadOnlyField()

    class Meta:
        model = CustomUser
        fields = ["id", "username", "display_name", "role", "role_code", "department"]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = CustomUser
        fields = ["username", "email", "password", "first_name", "last_name", "department"]

    def create(self, validated_data):
        password = validated_data.pop("password")
        # Self-registration always receives the least-privileged client role
        user = CustomUser(role=UserRole.CLIENT, **validated_data)
        user.set_password(password)
        user.save()
        if not user.client_code:
            user.client_code = f"C-{user.id:03d}"
            user.save(update_fields=["client_code"])
        return user


class AdminCreateUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = CustomUser
        fields = [
            "id",
            "username",
            "email",
            "password",
            "first_name",
            "last_name",
            "role",
            "department",
            "client_code",
            "developer_code",
            "phone",
            "is_active",
        ]
        read_only_fields = ["id"]

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = CustomUser(**validated_data)
        user.set_password(password)
        user.save()
        return user


class AdminUpdateUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=6)

    class Meta:
        model = CustomUser
        fields = [
            "first_name",
            "last_name",
            "email",
            "role",
            "department",
            "client_code",
            "developer_code",
            "phone",
            "is_active",
            "password",
        ]

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)
