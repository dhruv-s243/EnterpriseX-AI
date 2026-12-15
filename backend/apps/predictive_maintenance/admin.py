from django.contrib import admin

from .models import MachineTelemetry, MaintenanceAlert

admin.site.register(MachineTelemetry)
admin.site.register(MaintenanceAlert)
