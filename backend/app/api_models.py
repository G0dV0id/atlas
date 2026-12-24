from collections.abc import Sequence

from pydantic import BaseModel


class PaginatedResponse[T](BaseModel):
    items: Sequence[T]
    total: int
    page: int
    page_size: int
