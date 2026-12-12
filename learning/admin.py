from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import ContactMessage, Department, Faculty, SitePage, User

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (("University role", {"fields": ("role", "faculty_id", "department_id")}),)
    add_fieldsets = BaseUserAdmin.add_fieldsets + (("University role", {"fields": ("role", "faculty_id", "department_id")}),)
    list_display = ("username", "first_name", "email", "role", "faculty_id", "department_id", "is_staff")
    list_filter = ("role", "is_staff", "is_active")

admin.site.register(Faculty)
admin.site.register(Department)
@admin.register(SitePage)
class SitePageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "updated_at")
    readonly_fields = ("updated_at",)

@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "email", "submitted_at", "is_read")
    list_filter = ("is_read", "submitted_at")
    search_fields = ("first_name", "last_name", "email", "message")
    readonly_fields = ("first_name", "last_name", "email", "message", "submitted_at")
    fields = ("first_name", "last_name", "email", "message", "submitted_at", "is_read")

admin.site.site_header = "Mikhail Online University · Administration"
admin.site.site_title = "Mikhail Online University Admin"
admin.site.index_title = "Central accounts and department catalogue"
