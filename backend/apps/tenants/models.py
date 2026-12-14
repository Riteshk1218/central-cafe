import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from apps.core.models import TenantModel, TimeStampedModel
from apps.core.validators import upload_to_tenant, validate_image_file

from .permissions_catalog import ALL as ALL_PERMISSIONS

slug_validator = RegexValidator(r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$", "Use 3-40 lowercase letters, numbers or hyphens.")
color_validator = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a colour like #1f7a5a.")


class Cafe(TimeStampedModel):
    STATUS_ACTIVE = "active"
    STATUS_SUSPENDED = "suspended"
    STATUS_CHOICES = [(STATUS_ACTIVE, "Active"), (STATUS_SUSPENDED, "Suspended")]

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=40, unique=True, validators=[slug_validator],
                            help_text="Used for the cafe's subdomain, e.g. slug.centralcafe.in")
    custom_domain = models.CharField(max_length=190, null=True, blank=True, unique=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_cafes")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="branches",
                               help_text="Set for branches of a multi-branch business.")
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    pincode = models.CharField(max_length=10, blank=True)
    gstin = models.CharField(max_length=15, blank=True)
    fssai = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True)
    suspended_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "cafes"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def storefront_url(self):
        return settings.STOREFRONT_URL_TEMPLATE.format(slug=self.slug)


class CafeSettings(models.Model):
    cafe = models.OneToOneField(Cafe, on_delete=models.CASCADE, related_name="settings")
    currency = models.CharField(max_length=3, default="INR")
    # billing
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=5,
                                   validators=[MinValueValidator(0), MaxValueValidator(28)])
    prices_include_tax = models.BooleanField(default=False)
    service_charge_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0,
                                                 validators=[MinValueValidator(0), MaxValueValidator(20)])
    allow_offer_stacking = models.BooleanField(default=False)
    max_total_discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=50,
                                                     validators=[MinValueValidator(0), MaxValueValidator(100)])
    max_manual_discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=10,
                                                      validators=[MinValueValidator(0), MaxValueValidator(100)])
    round_off = models.BooleanField(default=True)
    bill_footer = models.CharField(max_length=255, blank=True, default="Thank you! Visit again.")
    next_order_number = models.PositiveIntegerField(default=1)
    # operations
    auto_deduct_stock = models.BooleanField(default=True)
    table_after_payment = models.CharField(max_length=20, default="cleaning",
                                           choices=[("cleaning", "Mark cleaning"), ("available", "Mark available")])
    # website / branding
    website_enabled = models.BooleanField(default=True)
    logo = models.ImageField(upload_to=upload_to_tenant("branding"), null=True, blank=True, validators=[validate_image_file])
    banner = models.ImageField(upload_to=upload_to_tenant("branding"), null=True, blank=True, validators=[validate_image_file])
    primary_color = models.CharField(max_length=7, default="#0f766e", validators=[color_validator])
    secondary_color = models.CharField(max_length=7, default="#f59e0b", validators=[color_validator])
    tagline = models.CharField(max_length=160, blank=True)
    about = models.TextField(blank=True)
    opening_hours = models.JSONField(default=dict, blank=True, help_text='e.g. {"mon": "9:00-22:00"}')
    social_links = models.JSONField(default=dict, blank=True)
    map_url = models.URLField(blank=True)
    accepts_takeaway = models.BooleanField(default=True)
    accepts_delivery = models.BooleanField(default=False)
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    min_delivery_order = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    # online (QR / website) order alerts. The portal alert is always on; email and WhatsApp are optional.
    order_alert_email_enabled = models.BooleanField(default=False)
    order_alert_emails = models.CharField(max_length=500, blank=True,
                                          help_text="Comma-separated email addresses that get new online order alerts.")
    order_alert_whatsapp_enabled = models.BooleanField(default=False)
    order_alert_whatsapp_numbers = models.CharField(max_length=300, blank=True,
                                                    help_text="Comma-separated WhatsApp numbers with country code, e.g. 919876543210.")
    order_alert_include_website = models.BooleanField(default=True,
                                                      help_text="Also send email/WhatsApp for website (takeaway/delivery) orders, not only QR table orders.")

    class Meta:
        db_table = "cafe_settings"

    def __str__(self):
        return f"Settings for {self.cafe}"


class CafeRole(TenantModel):
    key = models.SlugField(max_length=40)
    name = models.CharField(max_length=60)
    permissions = models.JSONField(default=list, blank=True)
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "roles"
        unique_together = [("cafe", "key")]
        ordering = ["id"]

    def __str__(self):
        return self.name

    def clean_permissions(self):
        self.permissions = sorted({p for p in self.permissions if p in ALL_PERMISSIONS})


class CafeMembership(TenantModel):
    """Links a user to a cafe with a role. This is also the employee record."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.ForeignKey(CafeRole, on_delete=models.PROTECT, related_name="members")
    is_owner = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    designation = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    joined_on = models.DateField(null=True, blank=True)
    monthly_salary = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "cafe_memberships"
        unique_together = [("cafe", "user")]
        ordering = ["id"]

    def __str__(self):
        return f"{self.user} @ {self.cafe} ({self.role})"

    @property
    def permissions(self):
        if self.is_owner:
            return list(ALL_PERMISSIONS)
        return list(self.role.permissions or [])

    def has_perm(self, code):
        return self.is_owner or code in (self.role.permissions or [])


class Attendance(TenantModel):
    membership = models.ForeignKey(CafeMembership, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField(db_index=True)
    check_in = models.DateTimeField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, default="present",
                              choices=[("present", "Present"), ("absent", "Absent"), ("leave", "Leave"), ("half_day", "Half day")])
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "attendance"
        unique_together = [("membership", "date")]
        ordering = ["-date"]


def new_token():
    return secrets.token_urlsafe(16)
