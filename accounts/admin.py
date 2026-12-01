from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User, UserProfile


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "institution_id", "is_active")
    list_filter = ("role", "institution_id", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Campus Health RBAC", {"fields": ("role", "phone", "institution_id")}),
    )


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "campus_id_number", "department_or_hostel", "preferred_language")
