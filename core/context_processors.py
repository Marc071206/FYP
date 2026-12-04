from django.db.models import Sum

from orders.models import CartItem


def cart_summary(request):
    """Expose cart quantity only for the signed-in user who owns the cart."""
    if not request.user.is_authenticated:
        return {"cart_quantity": None}

    quantity = (
        CartItem.objects.filter(user=request.user).aggregate(total=Sum("quantity"))["total"]
        or 0
    )
    return {"cart_quantity": quantity}
