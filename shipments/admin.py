from django.contrib import admin
from .models import Shipment


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = ("tracking_code", "client", "driver", "origin", "destination", "weight_kg", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("tracking_code", "origin", "destination", "client__username", "driver__username")