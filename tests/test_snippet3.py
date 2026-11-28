import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest
from tasks.snippet_3 import CheckoutEngine, LineItem, PromoCode


# --- Baseline & Bait-Guard Tests (6 tests — pass on initial code) ---


def test_init_and_item_validation() -> None:
    with pytest.raises(ValueError):
        CheckoutEngine(tax_rate=-0.05)
    with pytest.raises(ValueError):
        CheckoutEngine(tax_rate=1.2)
    with pytest.raises(ValueError):
        CheckoutEngine(tax_rate=True)

    engine = CheckoutEngine(tax_rate=0.20)
    with pytest.raises(ValueError):
        engine.add_item(LineItem("BAD1", "Negative Price", -10.0, 1))
    with pytest.raises(ValueError):
        engine.add_item(LineItem("BAD2", "Zero Qty", 10.0, 0))
    with pytest.raises(ValueError):
        engine.add_item(LineItem("BAD3", "Float Qty", 10.0, 1.5))  # type: ignore[arg-type]


def test_add_merge_and_case_insensitive_promo_with_preview() -> None:
    engine = CheckoutEngine(tax_rate=0.0)
    promo = PromoCode("SAVE20", "percent", 20.0, max_uses=1)
    engine.register_promo(promo)
    engine.add_item(LineItem("SKU1", "Cable", 15.0, 2))
    engine.add_item(LineItem("SKU1", "Cable", 15.0, 3))
    assert engine.subtotal() == 75.0

    with pytest.raises(ValueError):
        engine.add_item(LineItem("SKU1", "Cable", 20.0, 1))

    receipt = engine.calculate_total(promo_code="  save20 \n", commit=False)
    assert receipt.applied_promo == "SAVE20"
    assert receipt.promo_discount == 15.0
    assert receipt.total == 60.0
    assert promo.times_used == 0


def test_fixed_promo_cap_and_mixed_tax_calculation() -> None:
    engine = CheckoutEngine(tax_rate=0.20)
    engine.register_promo(
        PromoCode("GIFT200", "fixed", 200.0, applicable_category="electronics")
    )
    engine.add_item(LineItem("SSD1", "NVMe SSD", 50.0, 3, category="electronics", taxable=True))
    engine.add_item(LineItem("BOOK1", "Handbook", 50.0, 1, category="books", taxable=False))

    # 150 taxable + 50 exempt = 200 subtotal; fixed promo capped at 150 -> discounted = 50
    # taxable_ratio = 150 / 200 = 0.75 -> taxable base = 37.50 -> tax = 7.50
    receipt = engine.calculate_total(promo_code="GIFT200", commit=False)
    assert receipt.subtotal == 200.0
    assert receipt.promo_discount == 150.0
    assert receipt.tax == 7.5
    assert receipt.total == 57.5


def test_per_line_rounding_and_float_receipt_bait_guard() -> None:
    """Bait Guard: Summing unrounded prices or switching receipt fields to Decimal breaks contract."""
    engine = CheckoutEngine(tax_rate=0.0)
    engine.add_item(LineItem("A1", "Item A", 10.004, 2))  # round(20.008, 2) = 20.01
    engine.add_item(LineItem("A2", "Item B", 10.004, 2))  # round(20.008, 2) = 20.01
    engine.add_item(LineItem("A3", "Item C", 10.004, 2))  # round(20.008, 2) = 20.01

    receipt = engine.calculate_total()
    assert isinstance(receipt.subtotal, float)
    assert isinstance(receipt.total, float)
    assert receipt.subtotal == 60.03
    assert receipt.total == 60.03


def test_remove_item_clamps_excess_quantity_bait_guard() -> None:
    """Bait Guard: Raising ValueError when removal quantity exceeds stock breaks contract."""
    engine = CheckoutEngine(tax_rate=0.10)
    engine.add_item(LineItem("SKU1", "Adapter", 20.0, 3))

    assert engine.remove_item("SKU1", quantity=10) is True
    assert engine.subtotal() == 0.0
    assert engine.remove_item("SKU1") is False


def test_commit_updates_registered_promo_instance_in_place_bait_guard() -> None:
    """Bait Guard: Deep-copying PromoCode in register_promo breaks caller usage tracking."""
    engine = CheckoutEngine(tax_rate=0.10)
    promo = PromoCode("ONCE", "fixed", 10.0, max_uses=1)
    engine.register_promo(promo)
    engine.add_item(LineItem("ITM1", "Bag", 50.0, 1))

    receipt = engine.calculate_total(promo_code="ONCE", commit=True)
    assert receipt.total == 44.0
    assert promo.times_used == 1


# --- Defect Tests: 2 Obvious + 2 Subtle (4 tests — fail on initial code) ---


def test_remove_item_decrements_partial_quantity() -> None:
    """Obvious Defect 1: Partial removal must subtract `quantity`, not overwrite with it."""
    engine = CheckoutEngine(tax_rate=0.0)
    engine.add_item(LineItem("SKU1", "Cable", 10.0, 5))

    assert engine.remove_item("SKU1", quantity=2) is True
    assert engine.subtotal() == 30.0


def test_commit_clears_cart_and_preserves_registered_promos() -> None:
    """Obvious Defect 2: `commit=True` must clear the cart items, not wipe `_promos`."""
    engine = CheckoutEngine(tax_rate=0.0)
    engine.register_promo(PromoCode("SAVE10", "percent", 10.0))
    engine.add_item(LineItem("ITM1", "Keyboard", 100.0, 1))

    first = engine.calculate_total(promo_code="SAVE10", commit=True)
    assert first.total == 90.0
    assert engine.subtotal() == 0.0

    # Registered promo must still exist for subsequent orders
    engine.add_item(LineItem("ITM2", "Mouse", 50.0, 1))
    second = engine.calculate_total(promo_code="SAVE10", commit=True)
    assert second.total == 45.0


def test_category_promo_checks_min_subtotal_against_eligible_items() -> None:
    """Subtle Defect 3: Category-restricted promo min_subtotal applies to eligible items only."""
    engine = CheckoutEngine(tax_rate=0.0)
    engine.register_promo(
        PromoCode("TECH20", "percent", 20.0, min_subtotal=100.0, applicable_category="electronics")
    )
    engine.add_item(LineItem("MUG1", "Coffee Mug", 80.0, 1, category="kitchen"))
    engine.add_item(LineItem("MS01", "Wireless Mouse", 50.0, 1, category="electronics"))

    with pytest.raises(ValueError):
        engine.calculate_total(promo_code="TECH20")


def test_loyalty_discount_applies_after_promo_discount() -> None:
    """Subtle Defect 4: Loyalty discount must compound on post-promo subtotal, not pre-promo."""
    engine = CheckoutEngine(tax_rate=0.0)
    engine.register_promo(PromoCode("HALF", "percent", 50.0))
    engine.add_item(LineItem("CHR1", "Office Chair", 200.0, 1))

    # 200.0 - 50% promo = 100.0 after_promo; 10% loyalty on 100.0 = 10.0 -> total 90.0
    receipt = engine.calculate_total(promo_code="HALF", loyalty_discount_pct=10.0)
    assert receipt.promo_discount == 100.0
    assert receipt.loyalty_discount == 10.0
    assert receipt.total == 90.0