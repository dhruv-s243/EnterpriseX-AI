from django.contrib import admin

from .models import ForecastRecord, MLModelVersion

admin.site.register(MLModelVersion)
admin.site.register(ForecastRecord)
