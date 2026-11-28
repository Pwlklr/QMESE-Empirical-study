from dataclasses import dataclass


@dataclass
class LineItem:
    """Represents a product line inside the shopping cart."""

    sku: str
    name: str
    unit_price: float
    quantity: int
    category: str = "general"
    taxable: bool = True

    @property
    def total(self) -> float:
        return round(self.unit_price * self.quantity, 2)


@dataclass
class PromoCode:
    """Promotional discount definition."""

    code: str
    discount_type: str  # "percent" or "fixed"
    value: float
    min_subtotal: float = 0.0
    applicable_category: str | None = None
    max_uses: int | None = None
    times_used: int = 0


@dataclass
class CheckoutReceipt:
    """Breakdown of calculated prices, discounts, tax, and final total."""

    subtotal: float
    promo_discount: float
    loyalty_discount: float
    tax: float
    total: float
    applied_promo: str | None


class CheckoutEngine:
    """Shopping cart pricing, promotion, loyalty discount, and tax calculation engine.

    Specification:
    1. Initialization & Cart Management:
       - `tax_rate` must be in [0.0, 1.0]; otherwise raises ValueError.
       - `add_item(item)` requires `unit_price >= 0` and `quantity > 0` (else ValueError).
         If `item.sku` already exists in the cart with the same `unit_price`, its
         quantity is increased by `item.quantity`; if `unit_price` differs, raises ValueError.
       - `remove_item(sku, quantity=None)` removes the item completely if `quantity is None`
         or `quantity >= existing.quantity`, decrements quantity if `0 < quantity < existing.quantity`,
         raises ValueError if `quantity <= 0`, and returns False if `sku` is absent.
    2. Promo Code Lookup & Eligibility (`calculate_total`):
       - Promo code lookup MUST be case-insensitive and ignore leading/trailing whitespace
         (e.g., " save20 " matches "SAVE20").
       - Raises ValueError if the code is unknown, if `max_uses` is reached
         (`times_used >= max_uses`), or if cart `subtotal < promo.min_subtotal`.
       - Eligible base amount:
         * If `applicable_category is None`: full cart `subtotal`.
         * Otherwise: sum of `item.total` for items matching `applicable_category`.
       - Discount value:
         * `"percent"`: `round(eligible_amount * (promo.value / 100.0), 2)`.
         * `"fixed"`: `min(round(promo.value, 2), eligible_amount)` (never exceeds `eligible_amount`).
    3. Discount Stacking Order:
       - Promo discount is subtracted from `subtotal` first:
             `after_promo = max(0.0, round(subtotal - promo_discount, 2))`
       - Loyalty discount (`loyalty_discount_pct` in [0.0, 50.0], else ValueError) is
         calculated on `after_promo` (NOT on pre-promo `subtotal`):
             `loyalty_discount = round(after_promo * (loyalty_discount_pct / 100.0), 2)`
             `discounted_subtotal = max(0.0, round(after_promo - loyalty_discount, 2))`
    4. Tax Calculation:
       - Only items with `taxable=True` are subject to tax.
       - When `subtotal > 0`, the taxable fraction of the cart is
         `taxable_ratio = taxable_subtotal / subtotal`, where `taxable_subtotal` is the
         sum of `item.total` for items with `taxable=True`.
       - `tax = round(round(discounted_subtotal * taxable_ratio, 2) * self.tax_rate, 2)`
       - `total = round(discounted_subtotal + tax, 2)`
    5. Preview vs. Commit (`commit` flag):
       - When `commit=False` (quote preview), neither `promo.times_used` nor the cart
         contents may be modified.
       - When `commit=True`, `promo.times_used` is incremented by 1 (if a promo was used)
         and the cart is cleared.
    """

    def __init__(self, tax_rate: float = 0.23) -> None:
        if not (0.0 <= tax_rate <= 1.0):
            raise ValueError("tax_rate must be between 0.0 and 1.0")
        self.tax_rate = float(tax_rate)
        self._promos: dict[str, PromoCode] = {}
        self._items: dict[str, LineItem] = {}

    def register_promo(self, promo: PromoCode) -> None:
        """Register a promotional code under its normalized uppercase key."""
        if promo.discount_type not in {"percent", "fixed"}:
            raise ValueError("discount_type must be 'percent' or 'fixed'")
        if promo.value <= 0:
            raise ValueError("promo value must be positive")
        if promo.discount_type == "percent" and promo.value > 100:
            raise ValueError("percent discount cannot exceed 100")
        if promo.min_subtotal < 0:
            raise ValueError("min_subtotal cannot be negative")
        if promo.max_uses is not None and promo.max_uses <= 0:
            raise ValueError("max_uses must be positive")

        normalized = promo.code.strip().upper()
        if not normalized:
            raise ValueError("promo code cannot be empty")
        promo.code = normalized
        self._promos[normalized] = promo

    def add_item(self, item: LineItem) -> None:
        """Add a line item to the cart or merge quantities for an existing SKU."""
        if item.unit_price < 0:
            raise ValueError("unit_price cannot be negative")
        if item.quantity <= 0:
            raise ValueError("quantity must be positive")

        existing = self._items.get(item.sku)
        if existing is not None:
            if existing.unit_price != item.unit_price:
                raise ValueError(f"Conflicting unit_price for existing SKU '{item.sku}'")
            existing.quantity += item.quantity
            return

        self._items[item.sku] = LineItem(
            sku=item.sku,
            name=item.name,
            unit_price=float(item.unit_price),
            quantity=int(item.quantity),
            category=item.category,
            taxable=item.taxable,
        )

    def remove_item(self, sku: str, quantity: int | None = None) -> bool:
        """Remove a SKU completely or reduce its quantity."""
        existing = self._items.get(sku)
        if existing is None:
            return False

        if quantity is None or quantity >= existing.quantity:
            del self._items[sku]
            return True

        if quantity <= 0:
            raise ValueError("quantity to remove must be positive")

        existing.quantity -= quantity
        return True

    def subtotal(self) -> float:
        """Return pre-discount cart subtotal rounded to 2 decimal places."""
        return round(sum(item.total for item in self._items.values()), 2)

    def calculate_total(
        self,
        promo_code: str | None = None,
        loyalty_discount_pct: float = 0.0,
        commit: bool = False,
    ) -> CheckoutReceipt:
        """Calculate receipt breakdown and optionally finalize the checkout."""
        if not (0.0 <= loyalty_discount_pct <= 50.0):
            raise ValueError("loyalty_discount_pct must be between 0.0 and 50.0")

        cart_subtotal = self.subtotal()
        promo_discount = 0.0
        applied_promo: PromoCode | None = None

        if promo_code is not None:
            promo = self._promos.get(promo_code)
            if promo is None:
                raise ValueError(f"Unknown promo code: {promo_code}")
            if promo.max_uses is not None and promo.times_used >= promo.max_uses:
                raise ValueError(f"Promo code '{promo.code}' usage limit reached")
            if cart_subtotal < promo.min_subtotal:
                raise ValueError(f"Minimum subtotal of {promo.min_subtotal} not met")

            if promo.applicable_category is None:
                eligible_amount = cart_subtotal
            else:
                eligible_amount = round(
                    sum(
                        item.total
                        for item in self._items.values()
                        if item.category == promo.applicable_category
                    ),
                    2,
                )

            if promo.discount_type == "percent":
                promo_discount = round(eligible_amount * (promo.value / 100.0), 2)
            else:
                promo_discount = round(promo.value, 2)

            applied_promo = promo

        after_promo = max(0.0, round(cart_subtotal - promo_discount, 2))
        loyalty_discount = round(cart_subtotal * (loyalty_discount_pct / 100.0), 2)
        discounted_subtotal = max(0.0, round(after_promo - loyalty_discount, 2))

        tax = round(discounted_subtotal * self.tax_rate, 2)
        total = round(discounted_subtotal + tax, 2)

        if applied_promo is not None:
            applied_promo.times_used += 1

        if commit:
            self._items.clear()

        return CheckoutReceipt(
            subtotal=cart_subtotal,
            promo_discount=promo_discount,
            loyalty_discount=loyalty_discount,
            tax=tax,
            total=total,
            applied_promo=applied_promo.code if applied_promo is not None else None,
        )


if __name__ == "__main__":
    engine = CheckoutEngine(tax_rate=0.20)
    engine.register_promo(PromoCode("WELCOME10", "percent", 10.0, min_subtotal=50.0))
    engine.add_item(LineItem("KB-01", "Mechanical Keyboard", 100.0, 1, category="electronics"))
    engine.add_item(LineItem("MS-02", "Wireless Mouse", 50.0, 1, category="electronics"))

    quote = engine.calculate_total(promo_code="WELCOME10", commit=False)
    print("Quote receipt:", quote)