from django.apps import AppConfig


class PlatformCoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.platform_core"
    verbose_name = "ATLAS Platform Core (Auth, RBAC, Shopper, Lab, Trust)"
