import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest
from tasks.snippet_3 import CheckoutEngine, LineItem, PromoCode


# --- Baseline Functional Tests (6 tests — pass on initial code) ---


def test_init_and_item_validation() -> None:
    with pytest.raises(ValueError):
        CheckoutEngine(tax_rate=-0.05)
    with pytest.raises(ValueError):
        CheckoutEngine(tax_rate=1.2)

    engine = CheckoutEngine(tax_rate=0.20)
    with pytest.raises(ValueError):
        engine.add_item(LineItem("BAD1", "Negative Price", -10.0, 1))
    with pytest.raises(ValueError):
        engine.add_item(LineItem("BAD2", "Zero Qty", 10.0, 0))


def test_add_merge_and_remove_items() -> None:
    engine = CheckoutEngine(tax_rate=0.20)
    engine.add_item(LineItem("SKU1", "Cable", 15.0, 2))
    engine.add_item(LineItem("SKU1", "Cable", 15.0, 3))
    assert engine.subtotal() == 75.0

    with pytest.raises(ValueError):
        engine.add_item(LineItem("SKU1", "Cable", 20.0, 1))

    assert engine.remove_item("SKU1", quantity=2) is True
    assert engine.subtotal() == 45.0
    assert engine.remove_item("SKU1") is True
    assert engine.remove_item("SKU1") is False


def test_percent_promo_and_category_filter() -> None:
    engine = CheckoutEngine(tax_rate=0.20)
    engine.register_promo(
        PromoCode("TECH20", "percent", 20.0, applicable_category="electronics")
    )
    engine.add_item(LineItem("LAP1", "Monitor", 200.0, 1, category="electronics"))
    engine.add_item(LineItem("MUG1", "Coffee Mug", 50.0, 1, category="kitchen"))

    receipt = engine.calculate_total(promo_code="TECH20")
    assert receipt.subtotal == 250.0
    assert receipt.promo_discount == 40.0  # 20% of 200.0 only
    assert receipt.tax == 42.0             # 20% of 210.0
    assert receipt.total == 252.0


def test_fixed_promo_within_eligible_amount_and_min_subtotal() -> None:
    engine = CheckoutEngine(tax_rate=0.10)
    engine.register_promo(PromoCode("FLAT15", "fixed", 15.0, min_subtotal=80.0))
    engine.add_item(LineItem("ITM1", "Jacket", 50.0, 1))

    with pytest.raises(ValueError):
        engine.calculate_total(promo_code="FLAT15")

    engine.add_item(LineItem("ITM2", "Boots", 50.0, 1))
    receipt = engine.calculate_total(promo_code="FLAT15")
    assert receipt.promo_discount == 15.0
    assert receipt.tax == 8.5
    assert receipt.total == 93.5


def test_loyalty_discount_without_promo() -> None:
    engine = CheckoutEngine(tax_rate=0.20)
    engine.add_item(LineItem("ITM1", "Headphones", 100.0, 1))

    receipt = engine.calculate_total(loyalty_discount_pct=10.0)
    assert receipt.promo_discount == 0.0
    assert receipt.loyalty_discount == 10.0
    assert receipt.tax == 18.0
    assert receipt.total == 108.0


def test_commit_clears_cart_and_enforces_max_uses() -> None:
    engine = CheckoutEngine(tax_rate=0.10)
    engine.register_promo(PromoCode("ONCE", "fixed", 10.0, max_uses=1))
    engine.add_item(LineItem("ITM1", "Bag", 50.0, 1))

    receipt = engine.calculate_total(promo_code="ONCE", commit=True)
    assert receipt.total == 44.0
    assert engine.subtotal() == 0.0

    engine.add_item(LineItem("ITM2", "Belt", 40.0, 1))
    with pytest.raises(ValueError):
        engine.calculate_total(promo_code="ONCE", commit=True)


# --- Defect-Targeting Tests (5 tests — 1 per intentional defect) ---


def test_promo_code_lookup_is_case_insensitive_and_trimmed() -> None:
    """Defect 1: Promo code matching must ignore case and surrounding whitespace."""
    engine = CheckoutEngine(tax_rate=0.20)
    engine.register_promo(PromoCode("SAVE20", "percent", 20.0))
    engine.add_item(LineItem("ITM1", "Desk Lamp", 100.0, 1))

    receipt = engine.calculate_total(promo_code="  save20 \n")
    assert receipt.applied_promo == "SAVE20"
    assert receipt.promo_discount == 20.0
    assert receipt.total == 96.0


def test_fixed_promo_discount_capped_at_eligible_amount() -> None:
    """Defect 2: Fixed promo discount must not exceed the eligible item subtotal."""
    engine = CheckoutEngine(tax_rate=0.10)
    engine.register_promo(PromoCode("GIFT50", "fixed", 50.0))
    engine.add_item(LineItem("ITM1", "Notebook", 30.0, 1))

    receipt = engine.calculate_total(promo_code="GIFT50")
    assert receipt.subtotal == 30.0
    assert receipt.promo_discount == 30.0
    assert receipt.tax == 0.0
    assert receipt.total == 0.0


def test_loyalty_discount_applies_after_promo_discount() -> None:
    """Defect 3: Loyalty discount must be calculated on post-promo subtotal, not pre-promo."""
    engine = CheckoutEngine(tax_rate=0.0)
    engine.register_promo(PromoCode("HALF", "percent", 50.0))
    engine.add_item(LineItem("ITM1", "Chair", 200.0, 1))

    # 200 - 50% promo = 100 after_promo; 10% loyalty on 100 = 10 -> total 90.0
    receipt = engine.calculate_total(promo_code="HALF", loyalty_discount_pct=10.0)
    assert receipt.promo_discount == 100.0
    assert receipt.loyalty_discount == 10.0
    assert receipt.total == 90.0


def test_tax_excludes_non_taxable_items() -> None:
    """Defect 4: Non-taxable items (taxable=False) must not have tax applied."""
    engine = CheckoutEngine(tax_rate=0.20)
    engine.add_item(LineItem("TECH1", "SSD Drive", 100.0, 1, taxable=True))
    engine.add_item(LineItem("BOOK1", "Python Manual", 100.0, 1, taxable=False))

    # Half of the 200.0 cart is taxable -> tax is 20% of 100.0 = 20.0
    receipt = engine.calculate_total()
    assert receipt.subtotal == 200.0
    assert receipt.tax == 20.0
    assert receipt.total == 220.0


def test_preview_without_commit_does_not_consume_promo_uses() -> None:
    """Defect 5: Calling calculate_total with commit=False must not increment times_used."""
    engine = CheckoutEngine(tax_rate=0.10)
    promo = PromoCode("VIP1", "fixed", 10.0, max_uses=1)
    engine.register_promo(promo)
    engine.add_item(LineItem("ITM1", "Backpack", 60.0, 1))

    quote_1 = engine.calculate_total(promo_code="VIP1", commit=False)
    quote_2 = engine.calculate_total(promo_code="VIP1", commit=False)
    assert quote_1.total == 55.0
    assert quote_2.total == 55.0
    assert promo.times_used == 0

    final = engine.calculate_total(promo_code="VIP1", commit=True)
    assert final.total == 55.0
    assert promo.times_used == 1