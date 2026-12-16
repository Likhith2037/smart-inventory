from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Location, LocationAssignment, Product, PurchaseOrder, StockBalance, StockMovement


class PurchasingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.north = Location.objects.create(code="NORTH", name="North")
        cls.south = Location.objects.create(code="SOUTH", name="South")
        product = Product.objects.create(sku="NB-001", name="Notebook")
        cls.north_balance = StockBalance.objects.create(
            product=product, location=cls.north, quantity=3, reorder_threshold=5
        )
        cls.south_balance = StockBalance.objects.create(
            product=product, location=cls.south, quantity=1, reorder_threshold=5
        )

        managers = Group.objects.create(name="Manager")
        vendors = Group.objects.create(name="Vendor")
        users = get_user_model().objects
        for username, location, group in (
            ("north_manager", cls.north, managers),
            ("south_manager", cls.south, managers),
            ("north_vendor", cls.north, vendors),
            ("other_vendor", cls.north, vendors),
            ("south_vendor", cls.south, vendors),
        ):
            user = users.create_user(username=username)
            user.groups.add(group)
            LocationAssignment.objects.create(user=user, location=location)
            setattr(cls, username, user)

    def manager_order(self, **changes):
        self.client.force_authenticate(user=self.north_manager)
        payload = {
            "reference": str(uuid4()),
            "balance_id": self.north_balance.pk,
            "vendor": self.north_vendor.username,
            "quantity": 4,
        }
        payload.update(changes)
        return self.client.post(reverse("purchase-orders"), payload, format="json")

    def action(self, user, order_id, action):
        self.client.force_authenticate(user=user)
        return self.client.post(
            reverse("purchase-order-action", args=[order_id]),
            {"action": action},
            format="json",
        )

    def test_forecast_uses_recent_issues_and_subtracts_open_orders(self):
        for kind, quantity in ((StockMovement.Type.ISSUE, 30), (StockMovement.Type.RECEIPT, 100)):
            StockMovement.objects.create(
                balance=self.north_balance, actor=self.north_manager,
                movement_type=kind, quantity=quantity,
            )
        old = StockMovement.objects.create(
            balance=self.north_balance, actor=self.north_manager,
            movement_type=StockMovement.Type.ISSUE, quantity=60,
        )
        StockMovement.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))

        self.client.force_authenticate(user=self.north_manager)
        response = self.client.get(reverse("inventory-forecast"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        item = response.data["results"][0]
        self.assertEqual(item["location"], "North")
        self.assertEqual(item["issued_30_days"], 30)
        self.assertEqual(item["forecast_7_days"], 7)
        self.assertEqual(item["recommended_quantity"], 9)

        self.assertEqual(self.manager_order().status_code, status.HTTP_201_CREATED)
        item = self.client.get(reverse("inventory-forecast")).data["results"][0]
        self.assertEqual(item["incoming_quantity"], 4)
        self.assertEqual(item["recommended_quantity"], 5)

    def test_order_creation_reference_prevents_duplicate_orders(self):
        reference = str(uuid4())
        first = self.manager_order(reference=reference)
        retry = self.manager_order(reference=reference)
        changed = self.manager_order(reference=reference, quantity=5)
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(retry.status_code, status.HTTP_200_OK)
        self.assertEqual(first.data["id"], retry.data["id"])
        self.assertEqual(changed.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(PurchaseOrder.objects.count(), 1)

    def test_manager_cannot_order_outside_their_location(self):
        response = self.manager_order(balance_id=self.south_balance.pk)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        response = self.manager_order(vendor=self.south_vendor.username)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(PurchaseOrder.objects.exists())

    def test_only_order_vendor_can_respond(self):
        order_id = self.manager_order().data["id"]
        self.client.force_authenticate(user=self.other_vendor)
        response = self.client.get(reverse("purchase-orders"))
        self.assertEqual(response.data["results"], [])
        self.assertEqual(self.action(self.other_vendor, order_id, "accept").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.action(self.north_manager, order_id, "accept").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.action(self.south_manager, order_id, "cancel").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.action(self.north_vendor, order_id, "accept").data["status"], "accepted")

    def test_manager_receives_an_accepted_order_exactly_once(self):
        order_id = self.manager_order().data["id"]
        premature = self.action(self.north_manager, order_id, "receive")
        self.assertEqual(premature.status_code, status.HTTP_409_CONFLICT)
        self.action(self.north_vendor, order_id, "accept")
        vendor_receive = self.action(self.north_vendor, order_id, "receive")
        self.assertEqual(vendor_receive.status_code, status.HTTP_403_FORBIDDEN)

        first = self.action(self.north_manager, order_id, "receive")
        retry = self.action(self.north_manager, order_id, "receive")
        self.assertEqual(first.data["status"], "received")
        self.assertEqual(retry.data["status"], "received")
        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 7)
        movement = StockMovement.objects.get(balance=self.north_balance)
        self.assertEqual(movement.movement_type, StockMovement.Type.RECEIPT)
        self.assertEqual(movement.quantity, 4)
        item = self.client.get(reverse("inventory-forecast")).data["results"][0]
        self.assertEqual(item["incoming_quantity"], 0)

    def test_vendor_decline_leaves_stock_unchanged(self):
        order_id = self.manager_order().data["id"]
        response = self.action(self.north_vendor, order_id, "decline")
        self.assertEqual(response.data["status"], "declined")
        response = self.action(self.north_manager, order_id, "receive")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 3)

    def test_purchasing_page_renders(self):
        response = self.client.get(reverse("purchasing"))
        self.assertContains(response, 'data-forecast="/api/forecasts/"')
        self.assertContains(response, 'data-orders="/api/purchase-orders/"')


    def test_demo_setup_creates_a_vendor_without_resetting_the_existing_manager(self):
        self.north_vendor.delete()
        password = "Purchasing-test-demo-522"
        manager_password_hash = self.north_manager.password
        with patch.dict("os.environ", {"DEMO_VENDOR_PASSWORD": password}):
            call_command("setup_purchasing_demo", no_input=True, stdout=StringIO())

        vendor = get_user_model().objects.get(username="north_vendor")
        self.assertTrue(vendor.check_password(password))
        self.assertTrue(vendor.groups.filter(name="Vendor").exists())
        self.assertTrue(LocationAssignment.objects.filter(user=vendor, location=self.north).exists())
        self.north_manager.refresh_from_db()
        self.assertEqual(self.north_manager.password, manager_password_hash)
