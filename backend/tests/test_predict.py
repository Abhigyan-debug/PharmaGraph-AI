import pytest
from fastapi.testclient import TestClient

from app.core.config import BASE_DIR, settings
from app.main import app
from conftest import requires_db

WARFARIN, ASPIRIN, DAUNORUBICIN, ISOTHIPENDYL = "pg_000472", "pg_000702", "pg_000483", "pg_001377"
CYANOCOBALAMIN = "pg_000008"  # 2 known interactions: below the model's minimum
NOT_IN_MODEL = "pg_001657"  # supported in the app but has no fingerprint, so not a graph node

pytestmark = [requires_db, pytest.mark.skipif(not (BASE_DIR / settings.MODEL_PATH).exists(),
                                              reason="needs ml/artifacts/gcn_serving.npz")]

client = TestClient(app)


def predict(ids):
    return client.post("/api/v1/interactions/predict", json={"drug_ids": ids})


def test_scores_an_undocumented_pair():
    body = predict([WARFARIN, DAUNORUBICIN]).json()
    [prediction] = body["predictions"]
    assert prediction["result_type"] == "potential_gnn"
    assert prediction["pair"] == [WARFARIN, DAUNORUBICIN]
    assert prediction["probability"] >= 0.9 and prediction["confidence_band"] == "high"
    assert "not a confirmed clinical interaction" in prediction["explanation"]
    assert prediction["disclaimer"]
    assert body["confidence_bands"]["low"] == 0.5


def test_neighbourhood_lists_drugs_documented_with_both():
    [prediction] = predict([WARFARIN, DAUNORUBICIN]).json()["predictions"]
    shown = prediction["shared_partners"]
    assert 0 < len(shown) <= 6 <= prediction["shared_partner_count"] <= min(prediction["known_partners"])
    for partner in shown[:2]:
        for drug in (WARFARIN, DAUNORUBICIN):
            assert predict([drug, partner["id"]]).json()["pairs_documented"] == [sorted([drug, partner["id"]])]


def test_documented_pair_is_not_scored():
    body = predict([WARFARIN, ASPIRIN]).json()
    assert body["predictions"] == [] and body["pairs_documented"] == [[WARFARIN, ASPIRIN]]


def test_low_score_is_listed_not_predicted():
    body = predict([WARFARIN, ISOTHIPENDYL]).json()
    assert body["predictions"] == [] and body["pairs_below_threshold"] == [[WARFARIN, ISOTHIPENDYL]]


def test_cold_start_and_missing_drugs_are_refused():
    body = predict([WARFARIN, CYANOCOBALAMIN, NOT_IN_MODEL]).json()
    reasons = {tuple(p["pair"]): p["reason"] for p in body["pairs_not_scored"]}
    assert reasons[(CYANOCOBALAMIN, WARFARIN)] == "too_few_known_interactions"  # pairs come sorted
    assert reasons[(WARFARIN, NOT_IN_MODEL)] == "drug_not_in_model"


def test_every_pair_lands_in_exactly_one_list():
    ids = [WARFARIN, ASPIRIN, DAUNORUBICIN, ISOTHIPENDYL, CYANOCOBALAMIN]
    body = predict(ids).json()
    pairs = ([p["pair"] for p in body["predictions"]] + body["pairs_documented"]
             + [p["pair"] for p in body["pairs_not_scored"]] + body["pairs_below_threshold"])
    assert len(pairs) == body["pairs_checked"] == 10
    assert len({tuple(p) for p in pairs}) == 10


def test_order_of_selection_does_not_change_the_score():
    a = predict([WARFARIN, DAUNORUBICIN]).json()["predictions"]
    b = predict([DAUNORUBICIN, WARFARIN]).json()["predictions"]
    assert a == b


def test_unknown_drug_is_rejected():
    response = predict([WARFARIN, "pg_999999"])
    assert response.status_code == 422 and response.json()["error"] == "unknown_drug_ids"
