from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import ActivityLog, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'npm_nip', 'roll_number', 'ta_code', 'first_name', 'last_name', 'role', 'is_staff')
    fieldsets = UserAdmin.fieldsets + (('Data tambahan', {'fields': ('role', 'npm_nip', 'roll_number', 'ta_code')}),)
    add_fieldsets = UserAdmin.add_fieldsets + (('Data tambahan', {'fields': ('role', 'npm_nip', 'roll_number', 'ta_code')}),)


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'action', 'detail')
    list_filter = ('action',)
    search_fields = ('user__username', 'detail')
    # Log bersifat baca-saja agar tidak bisa dimanipulasi.
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
