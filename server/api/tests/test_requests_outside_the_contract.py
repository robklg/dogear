import httpx
import pytest

from dogear_api import models


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("method", "url", "status"),
    [
        ("GET", "https://dogear.test/api/no-such-path", httpx.codes.NOT_FOUND),
        ("GET", "https://dogear.test/outside-the-prefix", httpx.codes.NOT_FOUND),
        ("DELETE", "https://dogear.test/api/books", httpx.codes.METHOD_NOT_ALLOWED),
        ("PUT", "https://dogear.test/api/health", httpx.codes.METHOD_NOT_ALLOWED),
    ],
)
async def test_a_request_that_the_contract_does_not_describe_is_refused_with_a_code(
    client: httpx.AsyncClient, method: str, url: str, status: int
) -> None:
    response = await client.request(method, url)

    assert response.status_code == status
    assert models.Problem.model_validate_json(response.content).code == "request_malformed"


async def test_the_answer_to_a_method_that_a_path_does_not_have_names_the_ones_it_has(
    client: httpx.AsyncClient,
) -> None:
    response = await client.request("DELETE", "/books")

    assert response.headers["allow"] in {"GET", "POST"}
