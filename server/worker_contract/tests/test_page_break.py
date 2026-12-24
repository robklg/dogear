import pytest
from pydantic import ValidationError

from dogear_worker_contract.page_break import PageBreakRequest, PageBreakResponse


@pytest.mark.requirement("PRIV-002")
def test_a_request_holds_the_language_and_two_texts_and_nothing_else() -> None:
    assert set(PageBreakRequest.model_fields) == {"language", "first", "second"}


@pytest.mark.parametrize(
    ("language", "first", "second"),
    [("Dutch", "a", "b"), ("nl", "", "b"), ("nl", "a", ""), ("nl", "a", "b" * 10_001)],
    ids=["no code", "no first page", "no second page", "a text too long"],
)
def test_a_request_is_bounded(language: str, first: str, second: str) -> None:
    with pytest.raises(ValidationError):
        _ = PageBreakRequest(language=language, first=first, second=second)


def test_an_answer_names_its_origin() -> None:
    with pytest.raises(ValidationError):
        _ = PageBreakResponse(answer="runs_on", model_id="", instructions_version="page-break-1")
    with pytest.raises(ValidationError):
        _ = PageBreakResponse(answer="runs_on", model_id="m", instructions_version="")
