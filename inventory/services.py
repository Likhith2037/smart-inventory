from django.db import transaction

from .models import StockBalance, StockMovement, AuditEvent


class InsufficientStockError(ValueError):
    pass


@transaction.atomic
def issue_stock(*, balance_id, quantity, actor):
    return _record_movement(
        balance_id, quantity, actor, StockMovement.Type.ISSUE
    )


def receive_stock(*, balance_id, quantity, actor):
    return _record_movement(
        balance_id, quantity, actor, StockMovement.Type.RECEIPT
    )


@transaction.atomic
def _record_movement(balance_id, quantity, actor, movement_type):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Enter a positive whole number.")

    product_id = StockBalance.objects.values_list("product_id", flat=True).get(pk=balance_id)
    from .models import Product
    Product.objects.select_for_update().get(pk=product_id)
    balance = StockBalance.objects.select_for_update().get(pk=balance_id)
    old_quantity = balance.quantity
    if balance.product.is_archived:
        raise ValueError("This product is archived.")

    if movement_type == StockMovement.Type.ISSUE:
        if quantity > balance.quantity:
            raise InsufficientStockError("Not enough stock.")
        new_quantity = balance.quantity - quantity
    else:
        new_quantity = balance.quantity + quantity
        if new_quantity > 2_147_483_647:
            raise ValueError("The resulting balance is too large.")

    balance.quantity = new_quantity
    balance.save(update_fields=["quantity"])

    movement = StockMovement.objects.create(
        balance=balance,
        actor=actor,
        movement_type=movement_type,
        quantity=quantity,
    )
    AuditEvent.objects.create(actor=actor, action="stock." + movement_type,
                              target=str(balance.pk), location_id=balance.location_id)
    from .notifications import crossing_notifications
    crossing_notifications(balance, movement, old_quantity)
    return balance, movement