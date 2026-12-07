from fastapi.testclient import TestClient

from app.main import app
from conftest import requires_db

pytestmark = requires_db

client = TestClient(app)

PRESCRIPTION = """Dr. R. Sharma MBBS  Date 12/11/2026
1. Tab. Warfarin 5mg OD x 30 days
2. Cap. Omeprazole 20mg before breakfast, empty stomach
3. Tab Metformn 500 BD after food
4. Clopidogrel 75 mg"""


def match(text):
    return client.post("/api/v1/drugs/match", json={"text": text})


def test_finds_drugs_in_page_order_with_ocr_slips():
    found = match(PRESCRIPTION).json()
    assert [d["name"] for d in found] == ["Warfarin", "Omeprazole", "Metformin", "Clopidogrel"]
    metformin = found[2]
    assert metformin["read_as"] == "metformn" and metformin["id"]


def test_common_prescription_words_find_nothing():
    # "after" is close to a brand "Aftera"; "empty" is a junk synonym in the source data
    assert match("take after food, empty stomach, twice daily for weeks").json() == []


def test_brand_name_says_which_synonym_matched():
    [aspirin] = match("Tab aspirin 75").json()
    assert aspirin["name"] == "Acetylsalicylic acid" and aspirin["matched"]


def test_combination_brand_finds_every_ingredient():
    # Percocet is oxycodone + paracetamol; finding only one would hide the other's interactions.
    assert {d["name"] for d in match("Tab Percocet 5/325").json()} == {"Acetaminophen", "Oxycodone"}


def test_paracetamol_finds_acetaminophen():
    assert [d["name"] for d in match("Tab Paracetamol 500 mg").json()] == ["Acetaminophen"]


def test_empty_and_too_long_text():
    assert match("").json() == []
    assert match("x" * 5001).status_code == 422
