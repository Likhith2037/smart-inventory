from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from .models import (
    Location,
    LocationAssignment,
    Product,
    StockBalance,
    StockMovement,
    StockReceiptImport,
)


class StockWorkflowTests(APITestCase):
    password = "Inventory-test-pass-9406"

    @classmethod
    def setUpTestData(cls):
        north = Location.objects.create(name="North", code="NORTH")
        south = Location.objects.create(name="South", code="SOUTH")
        notebook = Product.objects.create(name="Notebook", sku="NB-001")
        cls.north_balance = StockBalance.objects.create(
            product=notebook, location=north, quantity=10
        )
        StockBalance.objects.create(product=notebook, location=south, quantity=2)

        users = get_user_model().objects
        storekeepers = Group.objects.create(name="Storekeeper")
        cls.north_user = users.create_user(username="north_storekeeper", password=cls.password)
        cls.south_user = users.create_user(username="south_storekeeper", password=cls.password)
        for user, location in ((cls.north_user, north), (cls.south_user, south)):
            user.groups.add(storekeepers)
            LocationAssignment.objects.create(user=user, location=location)

        cls.manager = users.create_user(username="north_manager", password=cls.password)
        cls.manager.groups.add(Group.objects.create(name="Manager"))
        LocationAssignment.objects.create(user=cls.manager, location=north)

    def stock_url(self, name):
        return reverse(name, kwargs={"balance_id": self.north_balance.pk})

    def test_receipt_saves_the_balance_and_movement_with_a_real_login_token(self):
        login = self.client.post(
            reverse("login"),
            {"username": self.north_user.username, "password": self.password},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

        receipt = self.client.post(self.stock_url("receive-stock"), {"quantity": 5}, format="json")
        self.assertEqual(receipt.status_code, status.HTTP_201_CREATED)

        detail = self.client.get(self.stock_url("stock-detail"))
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["quantity"], 15)
        movement = StockMovement.objects.get(pk=receipt.data["movement_id"])
        self.assertEqual(movement.balance, self.north_balance)
        self.assertEqual(movement.actor, self.north_user)
        self.assertEqual(movement.movement_type, StockMovement.Type.RECEIPT)
        self.assertEqual(movement.quantity, 5)

    def test_south_cannot_receive_issue_or_view_north_stock(self):
        self.client.force_authenticate(user=self.south_user)
        for name in ("receive-stock", "issue-stock"):
            with self.subTest(endpoint=name):
                response = self.client.post(self.stock_url(name), {"quantity": 3}, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.get(self.stock_url("stock-detail"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 10)
        self.assertFalse(StockMovement.objects.exists())

    def test_receipt_rejects_invalid_quantities_without_writing(self):
        self.client.force_authenticate(user=self.north_user)
        for payload in ({}, {"quantity": 0}, {"quantity": -1}, {"quantity": True}, {"quantity": 1.5}):
            with self.subTest(payload=payload):
                response = self.client.post(self.stock_url("receive-stock"), payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 10)
        self.assertFalse(StockMovement.objects.exists())

    def test_issue_saves_history_and_rejects_an_issue_larger_than_the_balance(self):
        self.client.force_authenticate(user=self.north_user)
        url = self.stock_url("issue-stock")
        accepted = self.client.post(url, {"quantity": 3}, format="json")
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED)
        rejected = self.client.post(url, {"quantity": 8}, format="json")
        self.assertEqual(rejected.status_code, status.HTTP_409_CONFLICT)
        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 7)
        movement = StockMovement.objects.get(balance=self.north_balance)
        self.assertEqual(movement.movement_type, StockMovement.Type.ISSUE)
        self.assertEqual(movement.quantity, 3)

    def test_archived_product_cannot_receive_stock(self):
        Product.objects.filter(pk=self.north_balance.product_id).update(is_archived=True)
        self.client.force_authenticate(user=self.north_user)
        response = self.client.post(self.stock_url("receive-stock"), {"quantity": 3}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 10)
        self.assertFalse(StockMovement.objects.exists())

    def test_dashboard_includes_the_threshold_and_only_assigned_locations(self):
        StockBalance.objects.filter(pk=self.north_balance.pk).update(quantity=5)
        self.client.force_authenticate(user=self.manager)
        response = self.client.get(reverse("low-stock"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [(item["location"], item["quantity"]) for item in response.data["results"]],
            [("North", 5)],
        )

        self.client.force_authenticate(user=self.north_user)
        response = self.client.get(reverse("low-stock"))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_stock_page_renders_both_forms(self):
        response = self.client.get(self.stock_url("stock-page"))
        self.assertContains(response, 'id="issue-form"')
        self.assertContains(response, 'id="receipt-form"')
        self.assertContains(response, self.stock_url("receive-stock"))
        self.assertContains(response, 'id="product-photo"')

    def test_dashboard_page_uses_the_canonical_api_url(self):
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'data-stock-url="/api/dashboard/low-stock/"')
        self.assertContains(response, 'data-upload-url="/api/products/image/"')
        self.assertContains(response, 'data-import-url="/api/stock/receipt-imports/"')

    def test_archive_preserves_existing_movements_and_hides_the_product(self):
        balance = self.north_balance
        StockBalance.objects.filter(product=balance.product).exclude(pk=balance.pk).delete()
        self.client.force_authenticate(user=self.north_user)
        issue = self.client.post(self.stock_url("issue-stock"), {"quantity": 10}, format="json")
        self.assertEqual(issue.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(user=self.manager)
        archive = self.client.post(reverse("product-archive", kwargs={"product_id": balance.product_id}))
        self.assertEqual(archive.status_code, status.HTTP_200_OK)
        catalog = self.client.get(reverse("product-list"), {"search": "NB-001"})
        self.assertEqual(catalog.data["results"], [])
        self.assertTrue(StockMovement.objects.filter(pk=issue.data["movement_id"]).exists())

    def test_archive_rejects_a_product_with_stock(self):
        balance = self.north_balance
        StockBalance.objects.filter(product=balance.product).exclude(pk=balance.pk).delete()
        self.client.force_authenticate(user=self.manager)
        archive = self.client.post(reverse("product-archive", kwargs={"product_id": balance.product_id}))
        self.assertEqual(archive.status_code, status.HTTP_409_CONFLICT)
        balance.product.refresh_from_db()
        self.assertFalse(balance.product.is_archived)


    def import_csv(self, csv_rows, reference="NORTH-DELIVERY-001"):
        contents = ("sku,location,quantity\n" + csv_rows).encode("utf-8")
        return self.client.post(
            reverse("receipt-import"),
            {
                "reference": reference,
                "file": SimpleUploadedFile("receipt.csv", contents, content_type="text/csv"),
            },
            format="multipart",
        )

    def test_bulk_receipt_saves_movements_and_reuses_the_same_reference(self):
        self.client.force_authenticate(user=self.manager)
        csv_rows = "NB-001,NORTH,2\nNB-001,NORTH,3\n"

        imported = self.import_csv(csv_rows)
        self.assertEqual(imported.status_code, status.HTTP_201_CREATED)
        self.assertEqual(imported.data["rows_received"], 2)
        repeated = self.import_csv(csv_rows, reference="north-delivery-001")
        self.assertEqual(repeated.status_code, status.HTTP_200_OK)
        self.assertTrue(repeated.data["replayed"])
        different = self.import_csv("NB-001,NORTH,4\n")
        self.assertEqual(different.status_code, status.HTTP_409_CONFLICT)

        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 15)
        self.assertEqual(StockReceiptImport.objects.count(), 1)
        self.assertEqual(
            list(StockMovement.objects.order_by("pk").values_list("movement_type", "quantity")),
            [(StockMovement.Type.RECEIPT, 2), (StockMovement.Type.RECEIPT, 3)],
        )

    def test_bulk_receipt_rejects_an_unassigned_location_with_its_row(self):
        self.client.force_authenticate(user=self.manager)
        response = self.import_csv("NB-001,NORTH,2\nNB-001,SOUTH,3\n")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Row 3", response.data["detail"])
        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 10)
        self.assertFalse(StockMovement.objects.exists())
        self.assertFalse(StockReceiptImport.objects.exists())

    def test_bulk_receipt_rolls_back_earlier_rows_if_a_later_write_fails(self):
        self.client.force_authenticate(user=self.manager)
        response = self.import_csv("NB-001,NORTH,2\nNB-001,NORTH,2147483647\n")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Row 3", response.data["detail"])
        self.north_balance.refresh_from_db()
        self.assertEqual(self.north_balance.quantity, 10)
        self.assertFalse(StockMovement.objects.exists())
        self.assertFalse(StockReceiptImport.objects.exists())

    def test_bulk_receipt_rejects_a_bad_quantity_with_its_row(self):
        self.client.force_authenticate(user=self.manager)
        response = self.import_csv("NB-001,NORTH,2\nNB-001,NORTH,1.5\n")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Row 3", response.data["detail"])
        self.assertFalse(StockMovement.objects.exists())

    def test_storekeeper_cannot_import_receipts(self):
        self.client.force_authenticate(user=self.north_user)
        response = self.import_csv("NB-001,NORTH,2\n")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(StockMovement.objects.exists())


class ProductImageTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        north = Location.objects.create(name="North", code="NORTH")
        south = Location.objects.create(name="South", code="SOUTH")
        cls.product = Product.objects.create(sku="MUG-001", name="Travel mug")
        cls.north_balance = StockBalance.objects.create(product=cls.product, location=north)
        cls.south = south

        users = get_user_model().objects
        managers = Group.objects.create(name="Manager")
        storekeepers = Group.objects.create(name="Storekeeper")
        for name, location, group in (
            ("manager", north, managers),
            ("north_worker", north, storekeepers),
            ("south_worker", south, storekeepers),
        ):
            user = users.create_user(username=name)
            user.groups.add(group)
            LocationAssignment.objects.create(user=user, location=location)
            setattr(cls, name, user)

    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.upload_url = reverse("product-image-upload")
        self.image_url = reverse("product-image", args=[self.product.pk])

    def photo(self):
        output = BytesIO()
        Image.new("RGBA", (8, 8), (20, 80, 120, 120)).save(output, format="PNG")
        return SimpleUploadedFile("sample.png", output.getvalue(), content_type="image/png")

    def upload(self, image):
        return self.client.post(
            self.upload_url,
            {"sku": self.product.sku, "image": image},
            format="multipart",
        )

    def test_manager_upload_and_stockkeeper_retrieval(self):
        self.client.force_authenticate(user=self.manager)
        response = self.upload(self.photo())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["image_url"], self.image_url)
        self.product.refresh_from_db()
        self.assertTrue(self.product.image.storage.exists(self.product.image.name))

        self.client.force_authenticate(user=self.north_worker)
        detail = self.client.get(reverse("stock-detail", args=[self.north_balance.pk]))
        self.assertEqual(detail.data["image_url"], self.image_url)
        response = self.client.get(self.image_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        with Image.open(BytesIO(b"".join(response.streaming_content))) as photo:
            self.assertEqual(photo.format, "JPEG")
            self.assertEqual(photo.size, (8, 8))
        response.close()

        self.client.force_authenticate(user=self.south_worker)
        response = self.client.get(self.image_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_upload_rejects_invalid_and_oversized_images(self):
        self.client.force_authenticate(user=self.manager)
        invalid = SimpleUploadedFile("fake.png", b"invalid", content_type="image/png")
        oversized = SimpleUploadedFile("large.png", b"x" * (2 * 1024 * 1024 + 1))
        for uploaded in (invalid, oversized):
            with self.subTest(name=uploaded.name):
                response = self.upload(uploaded)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.product.refresh_from_db()
        self.assertFalse(self.product.image)

    def test_storekeeper_and_out_of_scope_manager_cannot_upload(self):
        self.client.force_authenticate(user=self.north_worker)
        self.assertEqual(self.upload(self.photo()).status_code, status.HTTP_403_FORBIDDEN)

        StockBalance.objects.create(product=self.product, location=self.south)
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(self.upload(self.photo()).status_code, status.HTTP_403_FORBIDDEN)
        self.product.refresh_from_db()
        self.assertFalse(self.product.image)

    def test_replacing_photo_removes_previous_file(self):
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(self.upload(self.photo()).status_code, status.HTTP_201_CREATED)
        self.product.refresh_from_db()
        original = self.product.image.name

        with self.captureOnCommitCallbacks(execute=True):
            response = self.upload(self.photo())

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.product.refresh_from_db()
        self.assertNotEqual(self.product.image.name, original)
        self.assertFalse(self.product.image.storage.exists(original))
        self.assertTrue(self.product.image.storage.exists(self.product.image.name))
