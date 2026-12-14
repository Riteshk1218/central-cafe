from rest_framework import serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from apps.core.exceptions import BusinessError
from apps.core.tenancy import TenantSerializer, TenantViewSet

from .models import Expense, ExpenseCategory


class ExpenseCategorySerializer(TenantSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ["id", "name"]


class ExpenseSerializer(TenantSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Expense
        fields = ["id", "category", "category_name", "amount", "date", "description", "payment_method", "receipt",
                  "created_by_name", "created_at"]

    def get_created_by_name(self, obj):
        return (obj.created_by.full_name or obj.created_by.username) if obj.created_by else None


class ExpenseCategoryViewSet(TenantViewSet):
    queryset = ExpenseCategory.objects.all()
    serializer_class = ExpenseCategorySerializer
    permission_map = {"read": "expenses.manage", "write": "expenses.manage"}
    pagination_class = None

    def perform_destroy(self, instance):
        if instance.expenses.exists():
            raise BusinessError("This category has expenses and cannot be deleted.")
        super().perform_destroy(instance)


class ExpenseViewSet(TenantViewSet):
    queryset = Expense.objects.select_related("category", "created_by")
    serializer_class = ExpenseSerializer
    permission_map = {"read": "expenses.manage", "write": "expenses.manage"}
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = {"category": ["exact"], "date": ["gte", "lte", "exact"], "payment_method": ["exact"]}
    search_fields = ["description"]
    ordering_fields = ["date", "amount"]
    audit_entity = "expense"

    def perform_create(self, serializer):
        return serializer.save(cafe=self.request.cafe, created_by=self.request.user)
