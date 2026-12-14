from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Platform user. One user can be a member of several cafes (cafe_memberships).

    ``is_platform_admin`` marks Central Cafe super admins (the platform owner team).
    Passwords are hashed by Django (PBKDF2-SHA256 by default).
    """

    email = models.EmailField(blank=True, db_index=True)
    full_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    is_platform_admin = models.BooleanField(default=False)

    class Meta:
        db_table = "users"
        constraints = [
            models.UniqueConstraint(
                fields=["email"], condition=~models.Q(email=""), name="unique_nonblank_user_email"
            )
        ]

    @property
    def display_name(self):
        return self.full_name or self.get_full_name() or self.username
