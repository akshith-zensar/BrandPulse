from __future__ import annotations

from types import SimpleNamespace

import observability.tracing as tracing


def test_local_development_skips_phoenix_export_without_endpoint(monkeypatch, caplog):
    monkeypatch.setattr(tracing, "_INITIALISED", False)
    monkeypatch.setattr(
        tracing,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="development",
            phoenix_collector_endpoint="",
        ),
    )
    caplog.set_level("INFO", logger="tracing")

    tracing.init_tracing()

    assert tracing._INITIALISED is True
    assert "Phoenix trace export disabled in development" in caplog.text
