# Fixtures are automatically loaded from conftest.py

import os

import pytest
from momentum_client.manager import MomentumClientManager


def test_hent_tilbud_ikke_fundet(momentum_manager: MomentumClientManager):
    response = momentum_manager.tilbud.hent_tilbud("00000000-0000-0000-0000-000000000000")
    assert response is None


@pytest.mark.skipif(not os.getenv("TEST_TILBUDSID"), reason="TEST_TILBUDSID er ikke sat i .env")
def test_hent_tilbud(momentum_manager: MomentumClientManager):
    response = momentum_manager.tilbud.hent_tilbud(os.environ["TEST_TILBUDSID"])
    assert response is not None


def test_søg_kurser_ingen_resultater(momentum_manager: MomentumClientManager):
    assert momentum_manager.tilbud.søg_kurser("00000000-0000-0000-0000-000000000000") == []


@pytest.mark.skipif(not os.getenv("TEST_KURSUS_SØGETERM"), reason="TEST_KURSUS_SØGETERM er ikke sat i .env")
def test_søg_kurser(momentum_manager: MomentumClientManager):
    kurser = momentum_manager.tilbud.søg_kurser(os.environ["TEST_KURSUS_SØGETERM"])
    assert len(kurser) > 0
