from django.db import transaction, IntegrityError
from rest_framework import serializers

from .models import Product, StockBalance, AuditEvent


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "name", "sku", "version"]

class ProductCreateSerializer(serializers.ModelSerializer):
    location = serializers.CharField(max_length=20, write_only=True)

    class Meta:
        model = Product
        fields = ["id", "name", "sku", "location"]

    @transaction.atomic
    def create(self, validated_data):
        location = validated_data.pop("location")
        try:
            product = Product.objects.create(**validated_data)
        except IntegrityError as exc:
            raise serializers.ValidationError({"sku": "A product with this SKU already exists."}) from exc
        StockBalance.objects.create(product=product, location=location, quantity=0)
        request = self.context.get("request")
        if request:
            AuditEvent.objects.create(actor=request.user, action="product.create", target=str(product.pk), location=location)
        return product

class ProductUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "name", "sku", "version"]
        read_only_fields = ["id", "sku", "version"]

class LowStockSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="product.sku", read_only=True)
    product = serializers.CharField(source="product.name", read_only=True)
    location = serializers.CharField(source="location.name", read_only=True)

    class Meta:
        model = StockBalance
        fields = ["id", "sku", "product", "location", "quantity", "reorder_threshold"]