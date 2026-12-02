from django.db.models import Sum

from orders.models import CartItem


def cart_summary(request):
    """Expose the total number of units in the signed-in user's cart."""
    if not request.user.is_authenticated:
        return {"cart_quantity": 0}

    quantity = (
        CartItem.objects.filter(user=request.user).aggregate(total=Sum("quantity"))["total"]
        or 0
    )
    return {"cart_quantity": quantity}
