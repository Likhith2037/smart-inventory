from django.core.management.base import BaseCommand
from django.db import transaction
from inventory.models import Location, Product, StockBalance


class Command(BaseCommand):
    help = "Create 10,000 synthetic balances at a LOAD location on a dedicated test deployment."

    @transaction.atomic
    def handle(self,*args,**options):
        location,_=Location.objects.get_or_create(code="LOAD",defaults={"name":"Load test"})
        Product.objects.bulk_create([Product(sku=f"LOAD-{i:05}",name=f"Load product {i:05}") for i in range(10000)],ignore_conflicts=True)
        products=Product.objects.filter(sku__startswith="LOAD-")
        StockBalance.objects.bulk_create([StockBalance(product=p,location=location,quantity=1000000) for p in products],ignore_conflicts=True)
        self.stdout.write("LOAD balances ready. Assign load-test staff to LOAD using the Admin account form.")
