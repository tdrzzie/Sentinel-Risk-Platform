from __future__ import annotations

from sentinelrisk.connectors.base import InputAdapter


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, InputAdapter] = {}

    def register(self, name: str, adapter: InputAdapter) -> None:
        normalized = name.strip().lower()
        if not normalized:
            raise ValueError("adapter name must not be empty")
        if normalized in self._adapters:
            raise ValueError(f"adapter '{normalized}' is already registered")
        self._adapters[normalized] = adapter

    def get(self, name: str) -> InputAdapter | None:
        return self._adapters.get(name.strip().lower())

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))
