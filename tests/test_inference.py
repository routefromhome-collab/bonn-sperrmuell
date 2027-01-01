from sperrmuell_bonn.inference import infer_missing_dates


def make_job(key, old_dates):
    return (key, {"name": key, "district": "Test"}, {"dates": old_dates})


def test_infers_only_exact_signature_with_enough_agreeing_peers():
    old = ["2026-02-01", "2026-06-01", "2026-10-01"]
    jobs = [make_job(f"ok-{i}", old) for i in range(20)]
    jobs.append(make_job("missing", old))
    cache = {f"ok-{i}": ["2027-02-01", "2027-06-01", "2027-10-01"] for i in range(20)}
    assert infer_missing_dates(jobs, cache) == {
        "missing": ["2027-02-01", "2027-06-01", "2027-10-01"]
    }


def test_does_not_infer_when_peer_count_is_below_threshold():
    old = ["2026-02-01", "2026-06-01", "2026-10-01"]
    jobs = [make_job(f"ok-{i}", old) for i in range(19)]
    jobs.append(make_job("missing", old))
    cache = {f"ok-{i}": ["2027-02-01", "2027-06-01", "2027-10-01"] for i in range(19)}
    assert infer_missing_dates(jobs, cache) == {}


def test_does_not_infer_when_same_2026_signature_has_conflicting_2027_dates():
    old = ["2026-02-01", "2026-06-01", "2026-10-01"]
    jobs = [make_job(f"a-{i}", old) for i in range(20)]
    jobs += [make_job(f"b-{i}", old) for i in range(2)]
    jobs.append(make_job("missing", old))
    cache = {f"a-{i}": ["2027-02-01", "2027-06-01", "2027-10-01"] for i in range(20)}
    cache.update({f"b-{i}": ["2027-02-02", "2027-06-02", "2027-10-02"] for i in range(2)})
    assert infer_missing_dates(jobs, cache) == {}


def test_does_not_infer_from_different_2026_signature():
    old = ["2026-02-01", "2026-06-01", "2026-10-01"]
    other = ["2026-02-02", "2026-06-02", "2026-10-02"]
    jobs = [make_job(f"ok-{i}", old) for i in range(20)]
    jobs.append(make_job("missing", other))
    cache = {f"ok-{i}": ["2027-02-01", "2027-06-01", "2027-10-01"] for i in range(20)}
    assert infer_missing_dates(jobs, cache) == {}


def test_rejects_non_positive_peer_threshold():
    try:
        infer_missing_dates([], {}, min_peers=0)
    except ValueError as exc:
        assert "positive" in str(exc)
    else:
        raise AssertionError("expected ValueError")
