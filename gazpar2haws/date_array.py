from __future__ import annotations

import datetime as dt
import operator
from collections.abc import Callable
from datetime import timedelta
from itertools import accumulate
from typing import overload

from pydantic import BaseModel, model_validator


class DateArray(BaseModel):
    """One float value per day between start_date and end_date (both included).

    It is backed by a plain Python list: numpy is deliberately not used, as its recent wheels are built for x86-64-v2
    CPUs and crash on older ones. The arrays hold a few thousand values at most, so there is no need for it.
    """

    name: str | None = None
    start_date: dt.date
    end_date: dt.date
    array: list[float] | None = None
    initial_value: float | None = None

    @model_validator(mode="after")
    def set_array(self):
        if self.array is None:
            if self.initial_value is not None:
                self.array = [float(self.initial_value)] * ((self.end_date - self.start_date).days + 1)
            else:
                self.array = [0.0] * ((self.end_date - self.start_date).days + 1)
        return self

    # ----------------------------------
    def get(self, date: dt.date) -> float:

        if self.array is None:
            raise ValueError("Array is not initialized")

        return self.array[(date - self.start_date).days]

    # ----------------------------------
    def cumsum(self) -> DateArray:

        if self.array is None:
            raise ValueError("Array is not initialized")

        result = DateArray(name=f"cumsum_{self.name}", start_date=self.start_date, end_date=self.end_date)
        result.array = list(accumulate(self.array))
        return result

    # ----------------------------------
    def is_aligned_with(self, other: DateArray) -> bool:

        return self.start_date == other.start_date and self.end_date == other.end_date and len(self) == len(other)

    # ----------------------------------
    @overload
    def __getitem__(self, index: int) -> float: ...

    @overload
    def __getitem__(self, date: dt.date) -> float: ...

    @overload
    def __getitem__(self, date_slice: slice) -> DateArray: ...

    def __getitem__(self, key) -> float | DateArray:
        if self.array is None:
            raise ValueError("Array is not initialized")
        if isinstance(key, int):
            return self.array[key]
        if isinstance(key, dt.date):
            return self.get(key)
        if isinstance(key, slice):
            start_date: dt.date = key.start  # type: ignore
            end_date: dt.date = key.stop  # type: ignore
            start_index: int = (start_date - self.start_date).days
            end_index: int = (end_date - self.start_date).days
            if start_index < 0 or end_index > len(self.array):
                raise ValueError(
                    f"Date slice [{start_date}:{end_date}] is out of range [{self.start_date}:{self.end_date}]"
                )
            return DateArray(
                name=self.name,
                start_date=start_date,
                end_date=end_date + timedelta(-1),
                array=self.array[start_index:end_index],
            )
        raise TypeError("Key must be a date or a slice of dates")

    # ----------------------------------
    @overload
    def __setitem__(self, index: int, value: float): ...

    @overload
    def __setitem__(self, date: dt.date, value: float): ...

    @overload
    def __setitem__(self, date_slice: slice, value: float): ...

    @overload
    def __setitem__(self, date_slice: slice, value: DateArray): ...

    def __setitem__(self, key, value) -> None:
        if self.array is None:
            raise ValueError("Array is not initialized")
        if isinstance(key, int):
            self.array[key] = value
        elif isinstance(key, dt.date):
            self.array[(key - self.start_date).days] = value
        elif isinstance(key, slice):
            start_date: dt.date = key.start  # type: ignore
            end_date: dt.date = key.stop  # type: ignore
            start_index: int = (start_date - self.start_date).days
            end_index: int = (end_date - self.start_date).days
            if start_index < 0 or end_index > len(self.array):
                raise ValueError(
                    f"Date slice [{start_date}:{end_date}] is out of range [{self.start_date}:{self.end_date}]"
                )
            if isinstance(value, float):
                self.array[start_index:end_index] = [value] * (end_index - start_index)
            elif isinstance(value, DateArray):
                if value.array is None:
                    raise ValueError("Array is not initialized")
                if len(value.array) != end_index - start_index:
                    raise ValueError(
                        f"Cannot assign {len(value.array)} values to the date slice [{start_date}:{end_date}] "
                        f"of {end_index - start_index} values"
                    )
                self.array[start_index:end_index] = value.array
            else:
                raise TypeError("Value must be a float or a DateArray")
        else:
            raise TypeError("Key must be a date or a slice of dates")

    # ----------------------------------
    def __len__(self) -> int:

        if self.array is None:
            raise ValueError("Array is not initialized")

        return len(self.array)

    # ----------------------------------
    def __iter__(self):
        self._index = 0
        return self

    # ----------------------------------
    def __next__(self):
        if self._index < len(self.array):
            current_date = self.start_date + dt.timedelta(days=self._index)
            result = (current_date, self.array[self._index])
            self._index += 1
            return result
        raise StopIteration

    # ----------------------------------
    def _combine(self, other: DateArray | float, op: Callable[[float, float], float]) -> DateArray:

        if self.array is None:
            raise ValueError("Array is not initialized")

        result = DateArray(name=self.name, start_date=self.start_date, end_date=self.end_date)
        if isinstance(other, (int, float)):
            result.array = [op(value, other) for value in self.array]
            return result
        if isinstance(other, DateArray):
            if other.array is None:
                raise ValueError("Array is not initialized")
            if not self.is_aligned_with(other):
                raise ValueError(f"Date arrays {self} and {other} are not aligned")
            result.array = [op(left, right) for left, right in zip(self.array, other.array, strict=True)]
            return result

        raise TypeError("Other must be a date array or a number")

    # ----------------------------------
    @overload
    def __add__(self, other: DateArray) -> DateArray: ...

    @overload
    def __add__(self, other: float) -> DateArray: ...

    def __add__(self, other) -> DateArray:
        return self._combine(other, operator.add)

    # ----------------------------------
    @overload
    def __sub__(self, other: DateArray) -> DateArray: ...

    @overload
    def __sub__(self, other: float) -> DateArray: ...

    def __sub__(self, other) -> DateArray:
        return self._combine(other, operator.sub)

    # ----------------------------------
    @overload
    def __mul__(self, other: DateArray) -> DateArray: ...

    @overload
    def __mul__(self, other: float) -> DateArray: ...

    def __mul__(self, other) -> DateArray:
        return self._combine(other, operator.mul)

    # ----------------------------------
    @overload
    def __truediv__(self, other: DateArray) -> DateArray: ...

    @overload
    def __truediv__(self, other: float) -> DateArray: ...

    def __truediv__(self, other) -> DateArray:
        return self._combine(other, operator.truediv)

    # ----------------------------------
    def __str__(self) -> str:

        return f"DateArray(name={self.name}, start_date={self.start_date}, end_date={self.end_date}, array={self.array}, slots={(self.end_date - self.start_date).days + 1}, length={len(self)})"
