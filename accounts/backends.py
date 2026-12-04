from django.contrib.auth.backends import ModelBackend


class ActiveNotBannedBackend(ModelBackend):
    """Django's standard login check, plus: a banned user can never log in
    and is dropped from an existing session on the very next request."""

    def user_can_authenticate(self, user):
        return super().user_can_authenticate(user) and not user.is_banned