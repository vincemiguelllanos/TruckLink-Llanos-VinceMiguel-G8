import uuid
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Shipment(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_TRANSIT = "IN_TRANSIT", "In Transit"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"

    tracking_code = models.CharField(max_length=20, unique=True, editable=False)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="booked_shipments",
    )
    driver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_shipments",
    )
    origin = models.CharField(max_length=150)
    destination = models.CharField(max_length=150)
    cargo_description = models.TextField()
    weight_kg = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        errors = {}
        if self.weight_kg is not None and self.weight_kg <= Decimal("0"):
            errors["weight_kg"] = "Cargo weight must be greater than 0 kg."

        if (
            self.origin
            and self.destination
            and self.origin.strip().lower() == self.destination.strip().lower()
        ):
            errors["destination"] = "Destination must be different from origin."

        if self.status == self.Status.ASSIGNED and self.driver is None:
            errors["driver"] = "A driver must be assigned before marking a shipment as Assigned."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.tracking_code:
            self.tracking_code = f"TL-{uuid.uuid4().hex[:8].upper()}"
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.tracking_code} ({self.origin} → {self.destination} | {self.get_status_display()})"