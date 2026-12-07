from ml.pipelines.drug_uses import uses

# Real MeSH rows (action, tree number, note), as the SPARQL query returns them.
WARFARIN = [["Anticoagulants", "D27.505.954.502.119", "Agents that prevent BLOOD CLOTTING."],
            ["Rodenticides", "D27.720.031.700.853", "Substances used to destroy rats."],
            ["Rodenticides", "D27.888.723.853", "Substances used to destroy rats."]]
CHLOROTHIAZIDE = [["Diuretics", "D27.505.696.560.500", "Agents that promote the excretion of urine."],
                  ["Antihypertensive Agents", "D27.505.954.411.162", "Drugs used in the treatment of HYPERTENSION."],
                  ["Sodium Chloride Symporter Inhibitors", "D27.505.519.562.812", "Agents that inhibit symporters."],
                  ["Sodium Chloride Symporter Inhibitors", "D27.505.696.560.500.863", "Agents that inhibit symporters."]]


def test_therapeutic_use_kept_and_non_medical_dropped():
    assert uses(WARFARIN) == [{"name": "Anticoagulants", "note": "Agents that prevent blood clotting."}]


def test_effects_kept_after_therapeutic_uses_and_mechanisms_dropped():
    assert [u["name"] for u in uses(CHLOROTHIAZIDE)] == ["Antihypertensive Agents", "Diuretics"]


def test_no_actions_means_no_uses():
    assert uses([]) == []
