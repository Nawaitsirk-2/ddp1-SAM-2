from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from .models import log_activity


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    log_activity(user, 'Login')


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if user:
        log_activity(user, 'Logout')
