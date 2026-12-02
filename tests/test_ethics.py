import pytest
from pydantic import ValidationError

from dashboard.server import RunRequest


@pytest.mark.parametrize("field", ["gender", "caste", "religion", "race", "region", "age", "disability"])
def test_play_requests_reject_protected_trait_metadata(field):
    with pytest.raises(ValidationError) as error:
        RunRequest.model_validate({"game": "2048", field: "test value"})
    assert error.value.errors()[0]["type"] == "extra_forbidden"
