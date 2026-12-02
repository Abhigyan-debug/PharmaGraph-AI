import json
from types import SimpleNamespace

from ml.pipelines.ai_explanations import NOT_STATED, SYSTEM, explain, facts


def test_no_facts_means_the_model_is_not_asked():
    assert facts("Mystery", None, [], []) is None


def test_facts_carry_every_source():
    text = facts("Warfarin", "An anticoagulant.", [{"name": "Anticoagulants", "note": "Agents that prevent blood clotting."}],
                 ["Atrial Fibrillation", "Venous Thrombosis"])
    assert "Definition (MeSH): An anticoagulant." in text
    assert "Anticoagulants: Agents that prevent blood clotting." in text
    assert "May treat (MED-RT): Atrial Fibrillation, Venous Thrombosis" in text


def test_explain_sends_the_rules_and_a_schema_and_reads_json():
    sent = {}

    def create(**request):
        sent.update(request)
        return SimpleNamespace(output_text=json.dumps({"used_for": "Prevents blood clots.", "how_it_works": NOT_STATED}))

    client = SimpleNamespace(interactions=SimpleNamespace(create=create))
    result = explain(client, "gemini-3.5-flash-lite", "Drug: Warfarin")
    assert result.used_for == "Prevents blood clots." and result.how_it_works == NOT_STATED
    assert sent["system_instruction"] == SYSTEM and "Use only the facts" in SYSTEM
    assert set(sent["response_format"]["schema"]["properties"]) == {"used_for", "how_it_works"}
