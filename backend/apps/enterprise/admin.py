from django.contrib import admin

from .models import BusinessConfig, Company, Department, Plant


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "industry", "country", "currency", "is_active")
    search_fields = ("code", "name")


@admin.register(Plant)
class PlantAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "company", "sap_plant_code", "plant_type", "is_active")
    list_filter = ("company", "plant_type", "is_active")
    search_fields = ("code", "name", "sap_plant_code")


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "plant", "cost_center", "is_active")
    list_filter = ("plant", "is_active")
    search_fields = ("code", "name", "cost_center")


@admin.register(BusinessConfig)
class BusinessConfigAdmin(admin.ModelAdmin):
    list_display = ("company", "key", "updated_by", "updated_at")
    list_filter = ("company",)
    search_fields = ("key", "description")
