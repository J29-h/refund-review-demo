from datetime import date
from typing import Literal

from fastapi import Query
from pydantic import BaseModel, Field


class Filters(BaseModel):
    search: str = ''
    order_id: str = ''
    rrn: str = ''
    code: str = ''
    age: str = ''
    date_from: date | None = None
    date_to: date | None = None
    include_invalid: bool = True
    batch_id: int | None = None


def get_filters(search: str = Query('', max_length=256), order_id: str = Query('', max_length=256),
                rrn: str = Query('', max_length=256), code: str = Query('', max_length=255),
                age: Literal['', 'NEW', 'HISTORICAL'] = '', date_from: date | None = None,
                date_to: date | None = None, include_invalid: bool = True,
                batch_id: int | None = Query(None, ge=1)):
    from app.domain.errors import BusinessError
    if date_from and date_to and date_from > date_to:
        raise BusinessError('invalid_date_range')
    return Filters(search=search.strip(), order_id=order_id.strip(), rrn=rrn.strip(), code=code,
                   age=age, date_from=date_from, date_to=date_to, include_invalid=include_invalid, batch_id=batch_id)


class ConfirmImport(BaseModel):
    allow_repeat: bool = False


class ConfirmBatchDeletion(BaseModel):
    expected_records: int = Field(ge=0, strict=True)
