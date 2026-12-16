from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.db import connection, close_old_connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from .models import Location, LocationAssignment, Product, StockBalance, StockMovement


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks and independent connections.")
class PostgreSQLConcurrencyTests(TransactionTestCase):
    def test_two_independent_issues_cannot_oversell(self):
        location=Location.objects.create(code="RACE",name="Race")
        user=get_user_model().objects.create_user(username="race-user",password="Test-password-39493")
        from django.contrib.auth.models import Group
        user.groups.add(Group.objects.get_or_create(name="Storekeeper")[0])
        LocationAssignment.objects.create(user=user,location=location)
        product=Product.objects.create(sku="RACE-001",name="Race item")
        balance=StockBalance.objects.create(product=product,location=location,quantity=7)
        barrier=Barrier(2)

        def issue():
            close_old_connections()
            try:
                client=APIClient()
                client.force_authenticate(user=get_user_model().objects.get(pk=user.pk))
                barrier.wait(timeout=5)
                return client.post(f"/api/stock/{balance.pk}/issues/",{"quantity":6},format="json").status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(lambda _:issue(),range(2)))
        self.assertEqual(sorted(statuses),[201,409])
        balance.refresh_from_db()
        self.assertEqual(balance.quantity,1)
        self.assertEqual(StockMovement.objects.filter(balance=balance).count(),1)
