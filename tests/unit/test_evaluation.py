from atlas.evaluation import baseline_single_call, load_cases, score_comments, summarize
from atlas.llm import FakeLLM
from atlas.models import Hypotheses, Hypothesis


def test_corpus_and_single_call() -> None:
    cases = load_cases()
    assert len(cases) == 20 and sum(case.seeded for case in cases) == 16
    fake = FakeLLM([Hypotheses()])
    result, tokens, measured = baseline_single_call(fake, "diff")
    assert result.items == [] and len(fake.requests) == 1 and tokens > 0 and not measured


def test_scoring_counts_duplicates_and_clean_false_positives() -> None:
    case = load_cases()[0]
    comment = Hypothesis(id="x", path="ledger.py", line=8, title="Bug", explanation="why")
    assert score_comments(case, [comment, comment], [(7, 9)]) == (1, 1, 0)
    assert score_comments(case, [], [(7, 9)]) == (0, 0, 1)
    clean = load_cases()[-1]
    assert score_comments(clean, [comment], []) == (0, 1, 0)


def test_metrics_use_observations_not_constants() -> None:
    rows = [
        dict(
            pipeline="ATLAS",
            tp=1,
            fp=1,
            fn=1,
            seeded=True,
            comments=2,
            verified=1,
            hypotheses=2,
            tokens=10,
            seconds=2,
            state="DONE",
        ),
        dict(
            pipeline="ATLAS",
            tp=0,
            fp=1,
            fn=0,
            seeded=False,
            comments=1,
            verified=0,
            hypotheses=1,
            tokens=20,
            seconds=4,
            state="FAILED",
        ),
    ]
    scores = summarize(rows)["ATLAS"]
    assert scores["recall"] == 0.5
    assert scores["precision"] == 1 / 3
    assert scores["clean_pr_fpr"] == 1
    assert scores["seconds_per_pr"] == 3 and scores["completed"] == 1


def test_deleted_function_uses_deletion_boundary(tmp_path) -> None:
    from atlas.evaluation import create_case_repo, seeded_spans

    case = next(case for case in load_cases() if case.id == "16-removed-test")
    repo = create_case_repo(case, tmp_path / "fixture")
    spans = seeded_spans(case, repo)
    deleted_line = min(start for start, _ in spans)
    hypothesis = Hypothesis(
        id="removed",
        path=case.path,
        line=deleted_line,
        title="Removed test",
        explanation="Test is gone",
    )
    assert score_comments(case, [hypothesis], spans) == (1, 0, 0)
