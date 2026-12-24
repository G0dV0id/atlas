from collections.abc import Sequence
from typing import TypeVar

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy.orm import Query as SAQuery

T = TypeVar("T")


class PaginatedParams(BaseModel):
    page: int
    page_size: int


def get_pagination_params(
    page: int = Query(1, ge=1, description="Page number, starting from 1"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
) -> PaginatedParams:
    return PaginatedParams(page=page, page_size=page_size)


def paginate_query(query: SAQuery, params: PaginatedParams) -> tuple[Sequence, int]:
    """Applies limit and offset to a SQLAlchemy query and returns the items and total count."""
    total = query.count()
    items = query.limit(params.page_size).offset((params.page - 1) * params.page_size).all()
    return items, total
