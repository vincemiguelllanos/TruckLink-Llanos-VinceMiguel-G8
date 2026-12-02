from django import forms
from django.contrib.auth import get_user_model
from .models import Shipment

User = get_user_model()


def get_user_role(user):
    """Helper to support either user.role or user.profile.role."""
    if hasattr(user, "role") and user.role:
        return user.role.upper()
    if hasattr(user, "profile") and getattr(user.profile, "role", None):
        return user.profile.role.upper()
    return ""


class ClientShipmentForm(forms.ModelForm):
    class Meta:
        model = Shipment
        fields = ["origin", "destination", "cargo_description", "weight_kg"]
        widgets = {
            "origin": forms.TextInput(attrs={"placeholder": "e.g., Cebu City Port"}),
            "destination": forms.TextInput(attrs={"placeholder": "e.g., Mandaue Warehouse Hub"}),
            "cargo_description": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Describe cargo type, packaging, handling notes..."}
            ),
            "weight_kg": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }

    def clean_origin(self):
        value = self.cleaned_data.get("origin", "").strip()
        if not value:
            raise forms.ValidationError("Origin location is required.")
        return value

    def clean_destination(self):
        value = self.cleaned_data.get("destination", "").strip()
        if not value:
            raise forms.ValidationError("Destination location is required.")
        return value

    def clean_cargo_description(self):
        value = self.cleaned_data.get("cargo_description", "").strip()
        if not value:
            raise forms.ValidationError("Cargo description cannot be blank.")
        return value


class DispatcherShipmentForm(forms.ModelForm):
    class Meta:
        model = Shipment
        fields = ["driver", "status", "origin", "destination", "cargo_description", "weight_kg"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if hasattr(User, "role"):
            self.fields["driver"].queryset = User.objects.filter(role__iexact="DRIVER", is_active=True)
        else:
            self.fields["driver"].queryset = User.objects.filter(profile__role__iexact="DRIVER", is_active=True)

    def clean(self):
        cleaned_data = super().clean()
        driver = cleaned_data.get("driver")
        status = cleaned_data.get("status")

        # Auto-promote PENDING to ASSIGNED if dispatcher selected a driver
        if driver and status == Shipment.Status.PENDING:
            cleaned_data["status"] = Shipment.Status.ASSIGNED
            self.instance.status = Shipment.Status.ASSIGNED

        return cleaned_data


class DriverStatusForm(forms.ModelForm):
    ALLOWED_TRANSITIONS = {
        Shipment.Status.ASSIGNED: [Shipment.Status.ASSIGNED, Shipment.Status.IN_TRANSIT],
        Shipment.Status.IN_TRANSIT: [Shipment.Status.IN_TRANSIT, Shipment.Status.DELIVERED],
        Shipment.Status.DELIVERED: [Shipment.Status.DELIVERED],
    }

    class Meta:
        model = Shipment
        fields = ["status"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current_status = self.instance.status if self.instance and self.instance.pk else Shipment.Status.ASSIGNED
        allowed = self.ALLOWED_TRANSITIONS.get(current_status, [current_status])
        self.fields["status"].choices = [
            (choice_val, choice_label)
            for choice_val, choice_label in Shipment.Status.choices
            if choice_val in allowed
        ]

    def clean_status(self):
        new_status = self.cleaned_data.get("status")
        current_status = self.instance.status
        allowed = self.ALLOWED_TRANSITIONS.get(current_status, [])
        if new_status not in allowed:
            raise forms.ValidationError(
                f"Cannot change shipment status from {self.instance.get_status_display()} to {new_status}."
            )
        return new_status