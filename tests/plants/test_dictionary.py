from plants.dictionary import definitions, plan


def test_every_catalog_signal_becomes_a_valid_definition():
    from yont_io.domain.api import SignalDefinition

    for site in ("hes-a", "res-a"):
        defs = definitions(site)
        assert len({(d["equipment_id"], d["signal"]) for d in defs}) == len(defs)
        for d in defs:
            SignalDefinition.model_validate(d | {"revision": 1})
    flow = next(d for d in definitions("hes-a") if d["signal"] == "flow")
    assert flow["kind"] == "derived" and flow["derivation"]
    state = next(d for d in definitions("res-a") if d["signal"] == "unit_state")
    assert state["states"] == {"stopped": 0, "ready": 1, "generating": 2}


def test_plan_skips_matching_definitions_and_revises_changed_ones():
    wanted = definitions("hes-a")
    first, unchanged = plan({}, wanted)
    assert unchanged == 0 and {w["revision"] for w in first} == {1}

    stored = {(w["equipment_id"], w["signal"]): w for w in first}
    again, unchanged = plan(stored, wanted)
    assert again == [] and unchanged == len(wanted)

    key = ("generator-1", "bearing_temperature")
    stored[key] = stored[key] | {"normal_high": 99.0}
    changed, unchanged = plan(stored, wanted)
    assert [(w["equipment_id"], w["signal"], w["revision"]) for w in changed] == [(*key, 2)]
    assert unchanged == len(wanted) - 1
