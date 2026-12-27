from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'
    verbose_name = 'Platform Accounts'

    def ready(self):
        import accounts.access_signals  # noqa: F401
        import accounts.signals  # noqa: F401
        import accounts.project_client_access_hooks  # noqa: F401
        import accounts.platform_ai_hooks  # noqa: F401
        from django.db.models.signals import post_migrate

        from accounts.migration_hooks import bring_discoveries
        post_migrate.connect(bring_discoveries, sender=self, dispatch_uid='accounts_bring_discoveries')
