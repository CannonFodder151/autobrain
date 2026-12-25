"""AUT-2051: OBD2 fault codes -> parts recommendation engine."""

import pytest

from app.services.obd_parts import recommend_parts_for_codes


class _Vehicle:
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def test_recommend_parts_for_known_code():
    v = _Vehicle(make="Toyota", model="Corolla", year=2018, engine="1.8L", vin="1HGCM82633A004352")
    recs = recommend_parts_for_codes(["P0420"], v)
    assert len(recs) == 1
    r = recs[0]
    assert r["code"] == "P0420"
    assert r["part_name"] == "Catalytic Converter"
    assert r["fitment_confidence"] >= 0.85
    assert "cart_deep_link" in r
    assert r["vehicle"]["vin"] == "1HGCM82633A004352"


def test_recommend_parts_unknown_code_falls_back():
    v = _Vehicle(make="Honda", model="Civic", year=2015)
    recs = recommend_parts_for_codes(["P0999"], v)
    # no mapping -> empty
    assert recs == []


def test_recommend_parts_dedup():
    v = _Vehicle(make="Ford", model="Focus", year=2016)
    recs = recommend_parts_for_codes(["P0300", "P0301"], v)
    # spark plug appears once per code (dedup by code+name)
    names = [r["part_name"] for r in recs]
    assert names.count("Spark Plug") == 2  # once per code
