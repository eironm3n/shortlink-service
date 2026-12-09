from pydantic import BaseModel, HttpUrl, field_validator

from app.config import MAX_URL_LENGTH


class LinkCreate(BaseModel):
    target_url: HttpUrl

    @field_validator("target_url")
    @classmethod
    def _fits_in_column(cls, value: HttpUrl) -> HttpUrl:
        # HttpUrl allows up to 2083 characters; the column holds MAX_URL_LENGTH.
        # Checked after normalization, since that is the string that gets stored.
        if len(str(value)) > MAX_URL_LENGTH:
            raise ValueError(f"URL must be at most {MAX_URL_LENGTH} characters")
        return value


class LinkOut(BaseModel):
    code: str
    target_url: str
    short_url: str
    visits: int
