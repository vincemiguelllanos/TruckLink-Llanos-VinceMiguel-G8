import uuid
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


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
        on_delete=models.PROTECT,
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
    weight_kg = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(weight_kg__gt=Decimal("0.00")),
                name="shipment_weight_gt_zero",
            ),
        ]

    def clean(self):
        errors = {}

        if self.origin:
            self.origin = self.origin.strip()
        if self.destination:
            self.destination = self.destination.strip()
        if self.cargo_description:
            self.cargo_description = self.cargo_description.strip()

        if not self.origin:
            errors["origin"] = "Origin cannot be blank."
        if not self.destination:
            errors["destination"] = "Destination cannot be blank."
        if not self.cargo_description:
            errors["cargo_description"] = "Cargo description cannot be blank."

        if self.weight_kg is not None and self.weight_kg <= Decimal("0"):
            errors["weight_kg"] = "Cargo weight must be greater than 0 kg."

        if (
            self.origin
            and self.destination
            and self.origin.lower() == self.destination.lower()
        ):
            errors["destination"] = "Destination must be different from origin."

        # Driver is required for active or completed states
        requires_driver = {
            self.Status.ASSIGNED,
            self.Status.IN_TRANSIT,
            self.Status.DELIVERED,
        }
        if self.status in requires_driver and self.driver is None:
            errors["driver"] = f"A driver must be assigned when status is {self.get_status_display()}."

        # ISS-01: Prevent double-booking a driver who already has an active IN_TRANSIT shipment
        if self.driver is not None and self.status in {self.Status.ASSIGNED, self.Status.IN_TRANSIT}:
            busy_qs = Shipment.objects.filter(
                driver=self.driver,
                status=self.Status.IN_TRANSIT,
            )
            if self.pk:
                busy_qs = busy_qs.exclude(pk=self.pk)

            active_shipment = busy_qs.first()
            if active_shipment:
                errors["driver"] = (
                    f"Driver {self.driver.get_username()} already has an active In Transit shipment "
                    f"({active_shipment.tracking_code}) and cannot be assigned until it is delivered."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.tracking_code:
            self.tracking_code = f"TL-{uuid.uuid4().hex[:8].upper()}"
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.tracking_code} ({self.origin} -> {self.destination} | {self.get_status_display()})"