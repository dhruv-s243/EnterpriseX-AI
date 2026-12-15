from rest_framework import serializers

from .models import ForecastRecord, MLModelVersion


class MLModelVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = MLModelVersion
        fields = "__all__"


class ForecastRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ForecastRecord
        fields = "__all__"


class InventoryForecastRequestSerializer(serializers.Serializer):
    material_number = serializers.CharField(max_length=40, default="MAT-SP-901")
    horizon_days = serializers.IntegerField(min_value=1, max_value=30, default=7)


class ProductionForecastRequestSerializer(serializers.Serializer):
    work_center = serializers.CharField(max_length=32, default="WC-MACH-01")
    horizon_days = serializers.IntegerField(min_value=1, max_value=30, default=7)
