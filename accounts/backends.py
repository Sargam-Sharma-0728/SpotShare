from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrUsernameBackend(ModelBackend):
    """Authenticate using either the account username or email address."""
    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = username or kwargs.get('email')
        if not identifier or password is None:
            return None
        User = get_user_model()
        try:
            user = User.objects.get(Q(username__iexact=identifier) | Q(email__iexact=identifier))
        except (User.DoesNotExist, User.MultipleObjectsReturned):
            User().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None


def axes_username(request, credentials):
    """Normalize login identifiers so case variants share one lockout bucket."""
    identifier = str(credentials.get('username', '')).strip()
    if not identifier:
        return identifier
    User = get_user_model()
    user = User.objects.filter(Q(email__iexact=identifier) | Q(username__iexact=identifier)).only('username').first()
    return user.username if user else identifier.casefold()
