"""The metrics of eval/run_eval.py, on small cases worked out by hand."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.config import get_settings

SCRIPT = Path(__file__).resolve().parents[2] / "eval" / "run_eval.py"
spec = importlib.util.spec_from_file_location("run_eval", SCRIPT)
assert spec is not None and spec.loader is not None
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def test_recall_counts_only_the_first_five() -> None:
    found = ["a", "x", "b", "y", "z", "c"]
    assert run_eval.recall_at_k(found, {"a", "b", "c"}) == pytest.approx(2 / 3)
    assert run_eval.recall_at_k(found, {"q"}) == 0


def test_reciprocal_rank_uses_the_first_hit() -> None:
    assert run_eval.reciprocal_rank(["x", "b", "a"], {"a", "b"}) == 0.5
    assert run_eval.reciprocal_rank(["x"], {"a"}) == 0


def test_ranks_share_ties() -> None:
    assert run_eval.ranks([10, 30, 20, 30]) == [1, 3.5, 2, 3.5]


def test_spearman() -> None:
    assert run_eval.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1)
    assert run_eval.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1)
    # Only the order counts, not the distance.
    assert run_eval.spearman([1, 2, 3], [1, 2, 100]) == pytest.approx(1)


def test_mean_absolute_error() -> None:
    assert run_eval.mean_absolute_error([5, 7, 9], [6, 7, 6]) == pytest.approx(4 / 3)


def test_percentile_is_nearest_rank() -> None:
    values = list(range(1, 21))
    assert run_eval.percentile(values, 0.95) == 19
    assert run_eval.percentile([3.0], 0.95) == 3.0


def test_repeat_rate() -> None:
    assert run_eval.repeat_rate([["a", "b"], ["a", "b"], ["a", "b"]]) == 1
    assert run_eval.repeat_rate([["a", "b"], ["c", "d"], ["e", "a"]]) == 0.25


def test_scripted_answers() -> None:
    bank: dict[str, object] = {
        "question_id": "1",
        "model_answer": "An index is a tree.",
        "key_points": ["tree"],
    }
    project: dict[str, object] = {"question_id": None, "model_answer": "", "key_points": []}
    assert run_eval.scripted_answer(bank, 0) == "An index is a tree."
    assert run_eval.scripted_answer(project, 0) == run_eval.PROJECT_ANSWER
    assert run_eval.scripted_answer(bank, 1) == run_eval.UNSURE


def test_marks_are_added_to_saved_scores() -> None:
    answers = json.loads((SCRIPT.parent / "answers_labeled.json").read_text(encoding="utf-8"))
    items = [
        {
            "id": answer["id"],
            "human": None,
            "model": [6.0, 7.0],
            "model_mean": 6.5,
            "model_std": 0.71,
        }
        for answer in answers
    ]
    data, _ = run_eval.add_marks({"items": items, "repeats": 2, "evaluation_cost_usd": 0.1})
    assert [item["human"] for item in data["items"]] == [a["human_score"] for a in answers]
    assert data["labelled"] == sum(a["human_score"] is not None for a in answers)
    assert (data["mean_std"], data["evaluation_cost_usd"]) == (0.71, 0.1)


def test_the_reranker_is_switched_on_only_for_the_ablation() -> None:
    assert get_settings().reranker == "none"
    with run_eval.reranker_on():
        assert get_settings().reranker == "local"
    assert get_settings().reranker == "none"
