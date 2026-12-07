from ml.pipelines.build_tables import MAX_OTHER_NAMES, clean_synonyms

PUBCHEM = ["acetaminophen", "Paracetamol", "103-90-2", "Tylenol", "APAP"] + [f"Name {a}{b}" for a in "abcd" for b in "abcdefghij"]
BRANDS = [f"Brand {i:02d}" for i in range(74)] + ["Percocet"]


def test_generic_names_survive_many_brands():
    # Acetaminophen has 74 brands; "Paracetamol" used to be cut off behind them.
    kept = clean_synonyms(BRANDS, PUBCHEM, "Acetaminophen")
    assert "Paracetamol" in kept


def test_every_brand_is_kept():
    # A combination brand must point at each of its ingredients, so no brand is dropped.
    kept = clean_synonyms(BRANDS, PUBCHEM, "Acetaminophen")
    assert set(BRANDS) <= set(kept)
    assert len(kept) == MAX_OTHER_NAMES + len(BRANDS)


def test_no_codes_and_no_duplicates():
    kept = clean_synonyms(["TYLENOL"], PUBCHEM, "Acetaminophen")
    assert "103-90-2" not in kept  # not a name
    assert "acetaminophen" not in kept  # same as the display name
    assert [k.lower() for k in kept].count("tylenol") == 1
