import pytest

from maia_web.elo import EloRange


def test_clamp_inside_range_is_identity():
    r = EloRange(600, 2600)
    assert r.clamp(1500) == 1500
    assert r.clamp(600) == 600
    assert r.clamp(2600) == 2600


def test_clamp_outside_range():
    r = EloRange(600, 2600)
    assert r.clamp(0) == 600
    assert r.clamp(599.9) == 600
    assert r.clamp(2600.1) == 2600
    assert r.clamp(3000) == 2600
    assert r.clamp(-50) == 600


def test_contains():
    r = EloRange(600, 2600)
    assert r.contains(600) and r.contains(2600) and r.contains(1234.5)
    assert not r.contains(599) and not r.contains(2601)


@pytest.mark.parametrize("lo,hi", [(2600, 600), (1000, 1000), (float("nan"), 2600), (600, float("inf"))])
def test_invalid_range_rejected(lo, hi):
    with pytest.raises(ValueError):
        EloRange(lo, hi)
