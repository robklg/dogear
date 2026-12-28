"""The messages of the reading of a photo."""

import pytest
from pydantic import ValidationError

from dogear_worker_contract.page_reading import ReadPage

PAGE = {"number": 1, "text": "The fox waits.", "framing": "whole", "legibility": "clear"}


@pytest.mark.requirement("SCAN-001")
def test_a_page_that_names_no_orientation_has_none() -> None:
    assert ReadPage.model_validate(PAGE).orientation is None


@pytest.mark.requirement("SCAN-001")
@pytest.mark.parametrize("orientation", ["top", "right", "bottom", "left"])
def test_a_page_names_the_edge_at_which_its_top_lies(orientation: str) -> None:
    page = ReadPage.model_validate({**PAGE, "orientation": orientation})

    assert page.orientation == orientation


@pytest.mark.requirement("SCAN-001")
def test_another_word_is_no_orientation() -> None:
    with pytest.raises(ValidationError):
        _ = ReadPage.model_validate({**PAGE, "orientation": "sideways"})
