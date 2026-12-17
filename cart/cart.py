
from decimal import Decimal

from menu.models import Dish


class Cart:
    def __init__(self, request):
        self.session = request.session
        self.cart = self.session.get('cart', {})

        if not isinstance(self.cart, dict):
            self.cart = {}
            self.save()

        self.remove_deleted_dishes()

    def remove_deleted_dishes(self):
        valid_items = {}

        for dish_id, item in self.cart.items():
            if not isinstance(dish_id, str) or not dish_id.isdecimal():
                continue

            if int(dish_id) <= 0:
                continue

            if not isinstance(item, dict):
                continue

            quantity = item.get('quantity')

            if isinstance(quantity, bool) or not isinstance(quantity, int):
                continue

            if quantity <= 0:
                continue

            valid_items[dish_id] = item

        existing_dish_ids = set(
            Dish.objects.filter(
                id__in=[int(dish_id) for dish_id in valid_items]
            ).values_list('id', flat=True)
        )

        cleaned_cart = {
            dish_id: item
            for dish_id, item in valid_items.items()
            if int(dish_id) in existing_dish_ids
        }

        if cleaned_cart != self.cart:
            self.cart = cleaned_cart
            self.save()

    def add(self, dish, quantity=1, override_quantity=False):
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
            return

        if quantity == 0:
            return
        dish_id = str(dish.id)

        if dish_id not in self.cart:
            self.cart[dish_id] = {'quantity': 0}

        if override_quantity:
            self.cart[dish_id]['quantity'] = quantity
        else:
            self.cart[dish_id]['quantity'] += quantity

        self.save()

    def remove(self, dish):
        dish_id = str(dish.id)

        if dish_id in self.cart:
            del self.cart[dish_id]
            self.save()

    def save(self):
        self.session['cart'] = self.cart
        self.session.modified = True

    def __iter__(self):
        dish_ids = self.cart.keys()

        dishes = Dish.objects.filter(
            id__in=dish_ids
        ).select_related('category')

        dishes_dict = {dish.id: dish for dish in dishes}

        for dish_id, item in self.cart.items():
            dish = dishes_dict.get(int(dish_id))

            if dish:
                quantity = item['quantity']

                yield {
                    'dish': dish,
                    'quantity': quantity,
                    'total_price': dish.price * quantity,
                }

    def __len__(self):
        valid_dish_ids = set(
            Dish.objects.filter(
                id__in=self.cart.keys()
            ).values_list('id', flat=True)
        )

        return sum(
            item['quantity']
            for dish_id, item in self.cart.items()
            if int(dish_id) in valid_dish_ids
        )

    def get_total_price(self):
        return sum(
            (item['total_price'] for item in self),
            Decimal('0.00')
        )
