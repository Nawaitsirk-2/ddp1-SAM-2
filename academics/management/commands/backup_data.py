from django.core.management.base import BaseCommand

from accounts.views import create_backup_archive


class Command(BaseCommand):
    help = 'Membuat arsip cadangan database dan file media di folder backups/.'

    def handle(self, *args, **opts):
        dest = create_backup_archive()
        self.stdout.write(self.style.SUCCESS(f'Cadangan tersimpan: {dest}'))
