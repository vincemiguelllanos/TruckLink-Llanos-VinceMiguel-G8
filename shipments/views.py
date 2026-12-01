from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from .forms import ClientShipmentForm, DispatcherShipmentForm, DriverStatusForm, get_user_role
from .models import Shipment


@login_required
def shipment_list(request):
    role = get_user_role(request.user)
    if role == "DISPATCHER" or request.user.is_superuser:
        shipments = Shipment.objects.select_related("client", "driver").all()
    elif role == "DRIVER":
        shipments = Shipment.objects.select_related("client", "driver").filter(driver=request.user)
    else:
        shipments = Shipment.objects.select_related("client", "driver").filter(client=request.user)

    return render(request, "shipments/shipment_list.html", {"shipments": shipments, "role": role})


@login_required
def shipment_detail(request, pk):
    shipment = get_object_or_404(Shipment.objects.select_related("client", "driver"), pk=pk)
    role = get_user_role(request.user)

    is_owner = shipment.client == request.user
    is_assigned_driver = shipment.driver == request.user
    is_dispatcher = role == "DISPATCHER" or request.user.is_superuser

    if not (is_owner or is_assigned_driver or is_dispatcher):
        raise PermissionDenied("You do not have permission to view this shipment.")

    return render(request, "shipments/shipment_detail.html", {"shipment": shipment, "role": role})


@login_required
def shipment_create(request):
    role = get_user_role(request.user)
    if role not in ("CLIENT", "") and not request.user.is_superuser:
        messages.error(request, "Only clients can create new shipment bookings.")
        return redirect("shipment_list")

    if request.method == "POST":
        form = ClientShipmentForm(request.POST)
        if form.is_valid():
            shipment = form.save(commit=False)
            shipment.client = request.user
            shipment.save()
            messages.success(request, f"Shipment {shipment.tracking_code} created successfully.")
            return redirect("shipment_detail", pk=shipment.pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = ClientShipmentForm()

    return render(request, "shipments/shipment_form.html", {"form": form, "action": "Book New Shipment"})


@login_required
def shipment_update(request, pk):
    shipment = get_object_or_404(Shipment, pk=pk)
    role = get_user_role(request.user)

    if role == "DISPATCHER" or request.user.is_superuser:
        form_class = DispatcherShipmentForm
    elif role == "DRIVER" and shipment.driver == request.user:
        form_class = DriverStatusForm
    elif shipment.client == request.user:
        if shipment.status != Shipment.Status.PENDING:
            messages.error(request, "Only pending shipments can be edited by the client.")
            return redirect("shipment_detail", pk=shipment.pk)
        form_class = ClientShipmentForm
    else:
        raise PermissionDenied("You are not authorized to update this shipment.")

    if request.method == "POST":
        form = form_class(request.POST, instance=shipment)
        if form.is_valid():
            form.save()
            messages.success(request, f"Shipment {shipment.tracking_code} updated successfully.")
            return redirect("shipment_detail", pk=shipment.pk)
        messages.error(request, "Please fix the validation errors below.")
    else:
        form = form_class(instance=shipment)

    return render(
        request,
        "shipments/shipment_form.html",
        {"form": form, "shipment": shipment, "action": f"Update {shipment.tracking_code}"},
    )


@login_required
def shipment_delete(request, pk):
    shipment = get_object_or_404(Shipment, pk=pk)
    role = get_user_role(request.user)

    can_delete = (role == "DISPATCHER" or request.user.is_superuser) or (
        shipment.client == request.user and shipment.status == Shipment.Status.PENDING
    )
    if not can_delete:
        messages.error(request, "You cannot delete this shipment (only pending bookings can be deleted by clients).")
        return redirect("shipment_detail", pk=shipment.pk)

    if request.method == "POST":
        code = shipment.tracking_code
        shipment.delete()
        messages.success(request, f"Shipment {code} has been deleted.")
        return redirect("shipment_list")

    return render(request, "shipments/shipment_confirm_delete.html", {"shipment": shipment})