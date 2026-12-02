from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from accounts.models import UserProfile
from .models import Shipment

User = get_user_model()


def set_user_role(user, role):
    """Ensure a UserProfile exists with the given role ('client', 'driver', 'dispatcher', 'admin')."""
    profile, _ = UserProfile.objects.get_or_create(user=user)
    profile.role = role.lower()
    profile.save()
    return profile


class ShipmentHardeningTests(TestCase):
    def setUp(self):
        self.password = "StrongPass!234"
        self.client_user = User.objects.create_user(username="client1", password=self.password)
        self.other_client = User.objects.create_user(username="client2", password=self.password)
        self.driver1 = User.objects.create_user(username="driver1", password=self.password)
        self.driver2 = User.objects.create_user(username="driver2", password=self.password)
        self.dispatcher = User.objects.create_user(username="dispatcher1", password=self.password)

        set_user_role(self.client_user, "client")
        set_user_role(self.other_client, "client")
        set_user_role(self.driver1, "driver")
        set_user_role(self.driver2, "driver")
        set_user_role(self.dispatcher, "dispatcher")

        self.shipment = Shipment.objects.create(
            client=self.client_user,
            origin="Cebu City Port",
            destination="Mandaue Hub",
            cargo_description="Palletized electronics",
            weight_kg=Decimal("250.00"),
        )

    def test_1_login_required_on_shipment_views(self):
        """Unauthenticated requests to protected views redirect to login."""
        url = reverse("shipment_detail", kwargs={"pk": self.shipment.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_2_client_creates_shipment_with_auto_tracking_code(self):
        """Authenticated client can create a valid shipment and gets a TL- tracking code."""
        self.client.login(username="client1", password=self.password)
        response = self.client.post(
            reverse("shipment_create"),
            {
                "origin": "Lapu-Lapu Terminal",
                "destination": "Talisay Depot",
                "cargo_description": "Sealed crates",
                "weight_kg": "120.50",
            },
        )
        self.assertEqual(response.status_code, 302)
        created = Shipment.objects.get(origin="Lapu-Lapu Terminal")
        self.assertTrue(created.tracking_code.startswith("TL-"))
        self.assertEqual(created.client, self.client_user)
        self.assertEqual(created.status, Shipment.Status.PENDING)

    def test_3_validation_rejects_zero_weight_and_same_origin_destination(self):
        """Model and form validation block non-positive weight and matching origin/destination."""
        bad_shipment = Shipment(
            client=self.client_user,
            origin="Cebu City",
            destination="cebu city",
            cargo_description="Test cargo",
            weight_kg=Decimal("0.00"),
        )
        with self.assertRaises(ValidationError) as ctx:
            bad_shipment.full_clean()
        self.assertIn("weight_kg", ctx.exception.message_dict)
        self.assertIn("destination", ctx.exception.message_dict)

    def test_4_iss01_blocks_assigning_driver_with_active_in_transit_shipment(self):
        """ISS-01: Driver already IN_TRANSIT on one shipment cannot be assigned to another."""
        active_shipment = Shipment.objects.create(
            client=self.client_user,
            driver=self.driver1,
            origin="Cebu Port",
            destination="Consolacion Hub",
            cargo_description="Active load",
            weight_kg=Decimal("500.00"),
            status=Shipment.Status.IN_TRANSIT,
        )
        self.assertEqual(active_shipment.status, Shipment.Status.IN_TRANSIT)

        self.client.login(username="dispatcher1", password=self.password)
        response = self.client.post(
            reverse("shipment_update", kwargs={"pk": self.shipment.pk}),
            {
                "driver": self.driver1.pk,
                "status": Shipment.Status.ASSIGNED,
                "origin": self.shipment.origin,
                "destination": self.shipment.destination,
                "cargo_description": self.shipment.cargo_description,
                "weight_kg": str(self.shipment.weight_kg),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.shipment.refresh_from_db()
        self.assertIsNone(self.shipment.driver)
        self.assertEqual(self.shipment.status, Shipment.Status.PENDING)

    def test_5_iss01_allows_assigning_driver_after_delivery(self):
        """Once a driver's IN_TRANSIT shipment becomes DELIVERED, they can be assigned again."""
        first = Shipment.objects.create(
            client=self.client_user,
            driver=self.driver1,
            origin="Cebu Port",
            destination="Mandaue Hub",
            cargo_description="First load",
            weight_kg=Decimal("300.00"),
            status=Shipment.Status.IN_TRANSIT,
        )
        first.status = Shipment.Status.DELIVERED
        first.save()

        self.client.login(username="dispatcher1", password=self.password)
        response = self.client.post(
            reverse("shipment_update", kwargs={"pk": self.shipment.pk}),
            {
                "driver": self.driver1.pk,
                "status": Shipment.Status.ASSIGNED,
                "origin": self.shipment.origin,
                "destination": self.shipment.destination,
                "cargo_description": self.shipment.cargo_description,
                "weight_kg": str(self.shipment.weight_kg),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.driver, self.driver1)
        self.assertEqual(self.shipment.status, Shipment.Status.ASSIGNED)

    def test_6_ownership_check_blocks_other_client_from_detail_and_update(self):
        """Another client cannot view or update a shipment they do not own (403)."""
        self.client.login(username="client2", password=self.password)
        detail_resp = self.client.get(reverse("shipment_detail", kwargs={"pk": self.shipment.pk}))
        update_resp = self.client.get(reverse("shipment_update", kwargs={"pk": self.shipment.pk}))
        self.assertEqual(detail_resp.status_code, 403)
        self.assertEqual(update_resp.status_code, 403)

    def test_7_driver_can_advance_status_but_cannot_revert_delivered(self):
        """Assigned driver can move ASSIGNED -> IN_TRANSIT -> DELIVERED, but cannot revert."""
        self.shipment.driver = self.driver1
        self.shipment.status = Shipment.Status.ASSIGNED
        self.shipment.save()

        self.client.login(username="driver1", password=self.password)
        resp_transit = self.client.post(
            reverse("shipment_update", kwargs={"pk": self.shipment.pk}),
            {"status": Shipment.Status.IN_TRANSIT},
        )
        self.assertEqual(resp_transit.status_code, 302)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.IN_TRANSIT)

        resp_delivered = self.client.post(
            reverse("shipment_update", kwargs={"pk": self.shipment.pk}),
            {"status": Shipment.Status.DELIVERED},
        )
        self.assertEqual(resp_delivered.status_code, 302)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.DELIVERED)

        # Delivered shipments are locked against non-superuser modification
        resp_revert = self.client.post(
            reverse("shipment_update", kwargs={"pk": self.shipment.pk}),
            {"status": Shipment.Status.IN_TRANSIT},
        )
        self.assertEqual(resp_revert.status_code, 302)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.status, Shipment.Status.DELIVERED)

    def test_8_client_cannot_edit_non_pending_shipment(self):
        """Client loses edit permission once a shipment is ASSIGNED."""
        self.shipment.driver = self.driver1
        self.shipment.status = Shipment.Status.ASSIGNED
        self.shipment.save()

        self.client.login(username="client1", password=self.password)
        response = self.client.post(
            reverse("shipment_update", kwargs={"pk": self.shipment.pk}),
            {
                "origin": "Changed Origin",
                "destination": "Changed Destination",
                "cargo_description": "Changed cargo",
                "weight_kg": "100.00",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.origin, "Cebu City Port")

    def test_9_delete_requires_post_and_respects_permissions(self):
        """GET on delete does not delete; unauthorized user cannot delete; POST deletes for owner of PENDING."""
        delete_url = reverse("shipment_delete", kwargs={"pk": self.shipment.pk})

        self.client.login(username="client2", password=self.password)
        unauth_resp = self.client.post(delete_url)
        self.assertEqual(unauth_resp.status_code, 302)
        self.assertTrue(Shipment.objects.filter(pk=self.shipment.pk).exists())

        self.client.login(username="client1", password=self.password)
        get_resp = self.client.get(delete_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertTrue(Shipment.objects.filter(pk=self.shipment.pk).exists())

        post_resp = self.client.post(delete_url)
        self.assertEqual(post_resp.status_code, 302)
        self.assertFalse(Shipment.objects.filter(pk=self.shipment.pk).exists())

    def test_10_nonexistent_shipment_returns_404(self):
        """Requesting a missing shipment ID returns 404."""
        self.client.login(username="dispatcher1", password=self.password)
        response = self.client.get(reverse("shipment_detail", kwargs={"pk": 999999}))
        self.assertEqual(response.status_code, 404)