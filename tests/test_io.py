from data_pipeline.io import read_jsonl, write_jsonl


def test_write_is_atomic_and_round_trips(tmp_path):
    path = tmp_path / "a.jsonl"
    assert write_jsonl(path, [{"x": 1}, {"x": "é"}]) == 2
    assert list(read_jsonl(path)) == [{"x": 1}, {"x": "é"}]
    assert not (tmp_path / "a.jsonl.tmp").exists()
