from ml.pipelines.drug_conditions import conditions


def item(name, rela="may_treat", source="MEDRT"):
    # Shape documented for RxClass getClassByRxNormDrugId (lhncbc.nlm.nih.gov/RxNav/APIs).
    return {"minConcept": {"rxcui": "7052", "name": "morphine", "tty": "IN"},
            "rxclassMinConceptItem": {"classId": "D0", "className": name, "classType": "DISEASE"},
            "rela": rela, "relaSource": source}


def test_may_treat_conditions_sorted_and_unique():
    response = {"rxclassDrugInfoList": {"rxclassDrugInfo": [
        item("Intractable Pain"), item("Dyspnea"), item("Dyspnea"), item("Opioid Agonists", rela="has_moa")]}}
    assert conditions(response) == ["Dyspnea", "Intractable Pain"]


def test_no_classes_means_no_conditions():
    assert conditions({}) == []
    assert conditions({"rxclassDrugInfoList": {}}) == []
