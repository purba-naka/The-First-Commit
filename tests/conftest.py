import http.client

import pytest


@pytest.fixture(autouse=True)
def no_real_provider(monkeypatch):
    def refuse(self):
        raise AssertionError("tes mencoba menghubungi provider sungguhan")

    monkeypatch.setattr(http.client.HTTPSConnection, "connect", refuse)
