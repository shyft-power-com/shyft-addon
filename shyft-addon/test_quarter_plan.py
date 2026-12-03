"""Viertelstunden-Planung (siehe quarter_plan.py)."""
import pytest

import quarter_plan as qp


def _energy(powers, fractions=None):
    fractions = fractions or [1.0] * 4
    return sum(p * 0.25 * f for p, f in zip(powers, fractions))


def test_cheapest_quarters_are_filled_first_and_rest_goes_to_the_next():
    powers, overflow = qp.allocate_quarters(5.5, [0.30, 0.10, 0.20, 0.40], max_kw=11.0, min_kw=4.14)
    assert overflow == 0
    # 11 kW * 0,25 h = 2,75 kWh je Viertelstunde: zwei volle Viertelstunden, guenstigste zuerst
    assert powers == [0.0, 11.0, 11.0, 0.0]
    assert _energy(powers) == pytest.approx(5.5)


def test_remainder_quarter_takes_only_what_is_left():
    powers, _ = qp.allocate_quarters(4.0, [0.30, 0.10, 0.20, 0.40], max_kw=11.0, min_kw=0.0)
    assert powers[1] == pytest.approx(11.0)           # guenstigste voll (2,75 kWh)
    assert powers[2] == pytest.approx(5.0)            # Rest 1,25 kWh in der naechst-guenstigeren
    assert powers[0] == 0.0 and powers[3] == 0.0
    assert _energy(powers) == pytest.approx(4.0)


def test_remainder_below_minimum_is_topped_up_from_the_cheaper_quarter():
    # 2,9 kWh bei max 11 kW / min 4,14 kW: voll (2,75) + Rest 0,15 kWh waere unter dem Minimum von 1,035 kWh je Viertelstunde
    powers, _ = qp.allocate_quarters(2.9, [0.30, 0.10, 0.20, 0.40], max_kw=11.0, min_kw=4.14)
    active = [p for p in powers if p > 0]
    assert len(active) == 2 and all(p >= 4.14 - 1e-9 for p in active)
    assert _energy(powers) == pytest.approx(2.9)
    assert powers[1] > powers[2]  # die guenstigere Viertelstunde bekommt mehr


def test_uniform_prices_keep_the_energy_and_stay_valid():
    powers, _ = qp.allocate_quarters(3.0, [0.2] * 4, max_kw=11.0, min_kw=0.0)
    assert _energy(powers) == pytest.approx(3.0)
    assert all(0 <= p <= 11.0 for p in powers)


def test_switch_limit_prefers_a_contiguous_block():
    # guenstig: Viertelstunde 0 und 2 - das waere 3 Wechsel (an-aus-an-aus); erlaubt sind 2
    prices = [0.10, 0.50, 0.11, 0.60]
    powers, _ = qp.allocate_quarters(5.5, prices, max_kw=11.0, min_kw=4.14, max_switches=2)
    active = [p > 0 for p in powers]
    assert sum(1 for a, b in zip(active, active[1:]) if a != b) <= 2
    assert _energy(powers) == pytest.approx(5.5)
    unrestricted, _ = qp.allocate_quarters(5.5, prices, max_kw=11.0, min_kw=4.14, max_switches=9)
    assert unrestricted == [11.0, 0.0, 11.0, 0.0]
    assert qp.plan_energy_cost(powers, prices) >= qp.plan_energy_cost(unrestricted, prices)


def test_energy_above_capacity_is_reported_as_overflow():
    powers, overflow = qp.allocate_quarters(12.0, [0.2, 0.1, 0.3, 0.4], max_kw=11.0, min_kw=0.0)
    assert powers == [11.0] * 4
    assert overflow == pytest.approx(1.0)


def test_energy_below_minimum_cannot_be_split():
    powers, _ = qp.allocate_quarters(0.2, [0.2, 0.1, 0.3, 0.4], max_kw=11.0, min_kw=4.14)
    assert powers is None


def test_zero_energy_is_all_off():
    assert qp.allocate_quarters(0.0, [0.2] * 4, max_kw=11.0) == ([0.0] * 4, 0.0)


def test_elapsed_quarters_are_skipped_and_partial_quarter_scaled():
    fractions = [0.0, 0.4, 1.0, 1.0]
    powers, overflow = qp.allocate_quarters(3.0, [0.1, 0.1, 0.3, 0.2], max_kw=11.0, min_kw=0.0, fractions=fractions)
    assert powers[0] == 0.0
    assert _energy(powers, fractions) == pytest.approx(3.0)
    assert overflow == 0


def test_saving_versus_flat_distribution():
    prices = [0.30, 0.10, 0.20, 0.40]
    powers, _ = qp.allocate_quarters(4.0, prices, max_kw=11.0)
    saving = qp.flat_plan_cost(powers, prices) - qp.plan_energy_cost(powers, prices)
    assert saving == pytest.approx(4.0 * 0.25 - (2.75 * 0.10 + 1.25 * 0.20))
    assert saving > 0


def test_flat_prices_give_no_saving():
    prices = [0.2] * 4
    powers, _ = qp.allocate_quarters(4.0, prices, max_kw=11.0)
    assert qp.flat_plan_cost(powers, prices) - qp.plan_energy_cost(powers, prices) == pytest.approx(0)


def test_start_shift_when_price_falls_early_and_rises_later():
    # Stunde: 0,40 0,40 0,10 0,10 | danach 0,12 0,12 ...: Verschiebung um 2 Viertelstunden lohnt
    prices = [0.40, 0.40, 0.10, 0.10, 0.12, 0.12, 0.12, 0.12]
    shift, nominal, shifted = qp.best_start_shift(prices, 4)
    assert shift == 2 and nominal == pytest.approx(0.25) and shifted == pytest.approx(0.11)


def test_start_shift_one_quarter():
    prices = [0.30, 0.10, 0.10, 0.10, 0.10, 0.10, 0.50]
    assert qp.best_start_shift(prices, 4)[0] == 1


def test_no_shift_when_price_rises():
    assert qp.best_start_shift([0.10, 0.10, 0.10, 0.10, 0.50, 0.50, 0.50], 4)[0] == 0


def test_no_shift_for_tiny_gain_and_without_data():
    assert qp.best_start_shift([0.20, 0.2001, 0.20, 0.20, 0.20, 0.20], 4)[0] == 0
    assert qp.best_start_shift([0.4, 0.1, 0.1, 0.1], 4)[0] == 0  # keine Preise fuer eine Verschiebung


def test_start_shift_for_longer_runs():
    prices = [0.40, 0.40] + [0.10] * 8 + [0.12, 0.12]
    shift, nominal, shifted = qp.best_start_shift(prices, 8)
    assert shift == 2 and shifted < nominal


def test_largest_step_finds_the_jump_quarter():
    assert qp.largest_price_step([0.10, 0.10, 0.17, 0.17]) == (2, pytest.approx(0.07))
    assert qp.largest_price_step([0.20, 0.10, 0.10, 0.10]) == (1, pytest.approx(0.10))
    assert qp.largest_price_step([0.10, 0.10, 0.10, 0.16]) == (3, pytest.approx(0.06))


def test_small_steps_are_ignored():
    assert qp.largest_price_step([0.10, 0.12, 0.14, 0.13]) == (None, 0.0)
    assert qp.largest_price_step([0.10, 0.14, 0.10, 0.10]) == (None, 0.0)  # genau 4 ct sind noch kein Sprung
