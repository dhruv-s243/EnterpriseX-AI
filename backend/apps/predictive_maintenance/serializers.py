from rest_framework import serializers

from .models import MachineTelemetry, MaintenanceAlert


class MachineTelemetrySerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source="equipment.equipment_id", read_only=True)

    class Meta:
        model = MachineTelemetry
        fields = "__all__"


class MaintenanceAlertSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source="equipment.equipment_id", read_only=True)
    equipment_name = serializers.CharField(source="equipment.name", read_only=True)

    class Meta:
        model = MaintenanceAlert
        fields = "__all__"


class TelemetryInputSerializer(serializers.Serializer):
    equipment_id = serializers.CharField(max_length=32)
    spindle_temp_c = serializers.FloatField(min_value=0, max_value=300)
    vibration_rms = serializers.FloatField(min_value=0, max_value=100)
    hydraulic_pressure_bar = serializers.FloatField(min_value=0, max_value=1000)
    motor_current_a = serializers.FloatField(min_value=0, max_value=500)
    operating_hours = serializers.FloatField(min_value=0)
    hours_since_maintenance = serializers.FloatField(min_value=0)


class PredictReadingSerializer(serializers.Serializer):
    spindle_temp_c = serializers.FloatField(min_value=0, max_value=300)
    vibration_rms = serializers.FloatField(min_value=0, max_value=100)
    hydraulic_pressure_bar = serializers.FloatField(min_value=0, max_value=1000)
    motor_current_a = serializers.FloatField(min_value=0, max_value=500)
    operating_hours = serializers.FloatField(min_value=0)
    hours_since_maintenance = serializers.FloatField(min_value=0)
