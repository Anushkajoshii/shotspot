from evals import film_frames as ff


def test_frames_load_only_with_a_file_and_a_known_spot(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"x")
    (tmp_path / "b.jpg").write_bytes(b"x")
    labels = tmp_path / "labels.csv"
    labels.write_text(
        "file,place_key,film,note\n"
        "a.jpg,Q864862,Film A,\n"
        "missing.jpg,Q864862,Film B,\n"
        "../a.jpg,Q864862,Film C,\n"
        "b.jpg,Gateway,Film D,\n"
        "b.jpg,Q1,Film E,\n"
    )
    rows, problems = ff.load({"Q864862": {}}, labels)
    assert [r["film"] for r in rows] == ["Film A"]
    assert len(problems) == 4


def test_no_folder_means_no_frames_and_no_problems(tmp_path):
    assert ff.load(None, tmp_path / "labels.csv") == ([], [])


def test_numbers_and_when_they_gate():
    rows = [(True, True, True)] * 15 + [(False, True, True)] * 3 + [(False, False, False)] * 2
    out = ff.summarise(rows)
    assert out == {
        "n": 20,
        "recall@1": 0.75,
        "recall@5": 0.9,
        "answered": 0.9,
        "right_answers": 15 / 18,
        "gated": True,
    }
    assert ff.summarise(rows[:5])["gated"] is False
    assert ff.summarise([]) == {"n": 0}


def test_the_private_folder_is_never_committed():
    import subprocess

    out = subprocess.run(
        ["git", "check-ignore", "-q", str(ff.FRAMES_DIR / "frame.jpg")], cwd=ff.ROOT, check=False
    )
    assert out.returncode == 0
