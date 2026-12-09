import pytest
from pydantic import ValidationError

from app.config import MAX_CODE_LENGTH, Settings


def test_code_length_must_fit_in_the_column() -> None:
    assert Settings(code_length=MAX_CODE_LENGTH).code_length == MAX_CODE_LENGTH
    with pytest.raises(ValidationError):
        Settings(code_length=MAX_CODE_LENGTH + 1)
    with pytest.raises(ValidationError):
        Settings(code_length=3)
