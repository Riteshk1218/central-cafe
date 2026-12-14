import secrets

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TenantModel
from apps.core.validators import upload_to_tenant, validate_image_file


def qr_token():
    return secrets.token_urlsafe(12)


class DiningArea(TenantModel):
    name = models.CharField(max_length=60)
    code = models.CharField(max_length=8, help_text="Short prefix for table numbers, e.g. AC, NA, OT")
    description = models.CharField(max_length=255, blank=True)
    color = models.CharField(max_length=7, default="#e0f2fe")
    is_active = models.BooleanField(default=True, help_text="Available for seating and orders")
    qr_ordering_enabled = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    canvas_width = models.PositiveIntegerField(default=1000, validators=[MinValueValidator(400), MaxValueValidator(4000)])
    canvas_height = models.PositiveIntegerField(default=640, validators=[MinValueValidator(300), MaxValueValidator(4000)])
    # Floor background on the floor map: a built-in look, or an uploaded photo (carpet, tiles, wood...)
    FLOOR_STYLES = [("white", "Plain white"), ("wood", "Wooden floor"), ("tiles", "Tiles"), ("marble", "Marble"),
                    ("carpet", "Carpet"), ("image", "Uploaded image")]
    floor_style = models.CharField(max_length=10, choices=FLOOR_STYLES, default="white")
    floor_image = models.ImageField(upload_to=upload_to_tenant("floors"), null=True, blank=True,
                                    validators=[validate_image_file])

    class Meta:
        db_table = "dining_areas"
        ordering = ["sort_order", "id"]
        unique_together = [("cafe", "name")]

    def __str__(self):
        return self.name


class RestaurantTable(TenantModel):
    STATUS = [
        ("available", "Available"), ("occupied", "Occupied"), ("reserved", "Reserved"),
        ("order_placed", "Order placed / waiting"), ("bill_requested", "Bill requested"),
        ("cleaning", "Cleaning"), ("out_of_service", "Out of service"),
    ]
    SHAPES = [("round", "Round"), ("square", "Square"), ("rectangle", "Rectangle")]

    area = models.ForeignKey(DiningArea, on_delete=models.PROTECT, related_name="tables")
    number = models.CharField(max_length=20, help_text="Shown to staff and customers, e.g. AC-01")
    capacity = models.PositiveIntegerField(default=4, validators=[MinValueValidator(1), MaxValueValidator(50)])
    shape = models.CharField(max_length=12, choices=SHAPES, default="square")
    # layout (table_layouts): position on the area canvas, in canvas units
    x = models.IntegerField(default=40)
    y = models.IntegerField(default=40)
    width = models.PositiveIntegerField(default=90, validators=[MinValueValidator(40), MaxValueValidator(400)])
    height = models.PositiveIntegerField(default=90, validators=[MinValueValidator(40), MaxValueValidator(400)])
    rotation = models.IntegerField(default=0, validators=[MinValueValidator(0), MaxValueValidator(359)])
    status = models.CharField(max_length=20, choices=STATUS, default="available", db_index=True)
    status_changed_at = models.DateTimeField(null=True, blank=True)
    assigned_waiter = models.ForeignKey("tenants.CafeMembership", null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="assigned_tables")
    # table_qr_codes: random, unguessable token used in the public QR URL (no ids or private data)
    qr_token = models.CharField(max_length=32, unique=True, default=qr_token)
    is_active = models.BooleanField(default=True)
    assistance_requested_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "restaurant_tables"
        ordering = ["area__sort_order", "number"]
        unique_together = [("cafe", "number")]
        indexes = [models.Index(fields=["cafe", "status"])]

    def __str__(self):
        return self.number


class FloorObject(TenantModel):
    """Non-table items drawn on the floor map (counter, entrance, wall, plants, labels)."""

    KINDS = [("counter", "Counter"), ("entrance", "Entrance"), ("wall", "Wall"), ("plant", "Plant"),
             ("label", "Label"), ("kitchen", "Kitchen"), ("washroom", "Washroom")]
    area = models.ForeignKey(DiningArea, on_delete=models.CASCADE, related_name="floor_objects")
    kind = models.CharField(max_length=20, choices=KINDS, default="label")
    label = models.CharField(max_length=40, blank=True)
    x = models.IntegerField(default=20)
    y = models.IntegerField(default=20)
    width = models.PositiveIntegerField(default=120)
    height = models.PositiveIntegerField(default=40)
    rotation = models.IntegerField(default=0)

    class Meta:
        db_table = "floor_objects"


class TableReservation(TenantModel):
    STATUS = [("booked", "Booked"), ("seated", "Seated"), ("completed", "Completed"),
              ("cancelled", "Cancelled"), ("no_show", "No show")]
    table = models.ForeignKey(RestaurantTable, on_delete=models.CASCADE, related_name="reservations")
    customer_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True)
    party_size = models.PositiveIntegerField(default=2)
    reserved_for = models.DateTimeField(db_index=True)
    duration_minutes = models.PositiveIntegerField(default=90)
    status = models.CharField(max_length=12, choices=STATUS, default="booked")
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "table_reservations"
        ordering = ["reserved_for"]


class TableSession(TenantModel):
    """One occupancy of a table, used for occupancy time, turnover and peak-hour reports."""

    table = models.ForeignKey(RestaurantTable, on_delete=models.CASCADE, related_name="sessions")
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="table_sessions")
    started_at = models.DateTimeField(db_index=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    guests = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = "table_sessions"
        ordering = ["-started_at"]
