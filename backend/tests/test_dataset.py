import pytest

from evaluation.corpus_loader import load_chunks
from evaluation.dataset_loader import (
    find_label_errors,
    is_relevant,
    load_questions,
    save_questions,
)
from evaluation.report import END, START, replace_block


def test_matching_ignores_case_whitespace_and_curly_quotes():
    assert is_relevant("The  subject’s\nreal-life identity", ["subject's REAL-LIFE"])
    assert not is_relevant("Something else", ["subject's real-life"])


def test_every_label_points_to_a_real_passage():
    questions = load_questions()
    assert 50 <= len(questions) <= 100
    assert find_label_errors(questions, load_chunks()) == []


def test_wrong_page_is_reported():
    question = dict(load_questions()[0], page=999)
    assert "no evidence" in find_label_errors([question], load_chunks())[0]


def test_saving_questions_round_trips(tmp_path):
    path = tmp_path / "questions.jsonl"
    save_questions(load_questions(), path)
    assert load_questions(path) == load_questions()


def test_readme_block_is_replaced_and_the_rest_is_kept():
    text = f"before\n{START}\nold\n{END}\nafter"
    assert replace_block(text, "new") == f"before\n{START}\nnew\n{END}\nafter"
    with pytest.raises(ValueError):
        replace_block("no markers", "new")
