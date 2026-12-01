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
            "cargo_description": forms.Textarea(attrs={"rows": 3, "placeholder": "Describe cargo type, packaging, handling notes..."}),
            "weight_kg": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }


class DispatcherShipmentForm(forms.ModelForm):
    class Meta:
        model = Shipment
        fields = ["driver", "status", "origin", "destination", "cargo_description", "weight_kg"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter driver dropdown to users with the DRIVER role
        if hasattr(User, "role"):
            self.fields["driver"].queryset = User.objects.filter(role__iexact="DRIVER")
        else:
            self.fields["driver"].queryset = User.objects.filter(profile__role__iexact="DRIVER")


class DriverStatusForm(forms.ModelForm):
    class Meta:
        model = Shipment
        fields = ["status"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [
            (Shipment.Status.ASSIGNED, "Assigned"),
            (Shipment.Status.IN_TRANSIT, "In Transit"),
            (Shipment.Status.DELIVERED, "Delivered"),
        ]