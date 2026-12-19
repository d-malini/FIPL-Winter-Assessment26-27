from django.contrib.auth import authenticate, login, logout
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CustomUser, UserRole
from .permissions import IsAdminRole, IsStaffOrAdmin
from .serializers import (
    AdminCreateUserSerializer,
    AdminUpdateUserSerializer,
    LoginSerializer,
    RegisterSerializer,
    UserSerializer,
    UserSummarySerializer,
    role_dashboard_url,
)


class RegisterView(generics.CreateAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(request=LoginSerializer, responses={200: UserSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None or not user.is_active:
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_401_UNAUTHORIZED)
        login(request, user)
        data = UserSerializer(user).data
        data["redirect_url"] = role_dashboard_url(user.role)
        return Response(data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response({"detail": "Signed out."}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: UserSerializer})
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class AssignableDirectoryView(APIView):
    """List support/functional staff and developers for assignment dropdowns."""
    permission_classes = [IsStaffOrAdmin]

    def get(self, request):
        role = request.query_params.get("role")
        qs = CustomUser.objects.filter(is_active=True)
        if role == "developer":
            qs = qs.filter(role=UserRole.DEVELOPER)
        elif role == "support":
            qs = qs.filter(role__in=[UserRole.SUPPORT, UserRole.FUNCTIONAL])
        else:
            qs = qs.filter(role__in=[UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.DEVELOPER])
        return Response(UserSummarySerializer(qs, many=True).data)


class UserAdminViewSet(viewsets.ModelViewSet):
    """Admin-only CRUD for managing portal users and roles."""
    queryset = CustomUser.objects.all().order_by("role", "username")
    permission_classes = [IsAdminRole]
    filterset_fields = ["role", "is_active"]
    search_fields = ["username", "email", "first_name", "last_name", "department"]

    def get_serializer_class(self):
        if self.action == "create":
            return AdminCreateUserSerializer
        if self.action in ("update", "partial_update"):
            return AdminUpdateUserSerializer
        return UserSerializer

    @action(detail=False, methods=["get"], permission_classes=[IsStaffOrAdmin])
    def assignable(self, request):
        qs = CustomUser.objects.filter(
            is_active=True,
            role__in=[UserRole.SUPPORT, UserRole.FUNCTIONAL, UserRole.DEVELOPER],
        )
        return Response(UserSummarySerializer(qs, many=True).data)
