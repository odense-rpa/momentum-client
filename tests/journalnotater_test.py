# Fixtures are automatically loaded from conftest.py

from datetime import datetime, timezone

from momentum_client.manager import MomentumClientManager


def test_hent_journalnotater(momentum_manager: MomentumClientManager, test_virksomhedsid):
    """Test hent_journalnotater with a valid reference ID."""
    reference_id = "0000c9d7-8e5e-462e-8e53-54afe4bbec32"
    response = momentum_manager.journalnotater.hent_journalnotater(reference_id)
    assert response is not None
    assert isinstance(response, (dict, list))

def test_opret_journalnotat(momentum_manager: MomentumClientManager, test_cpr):    
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    sager = momentum_manager.borgere.hent_sager(borger)
    assert sager is not None
    sag = sager[0]
    
    response = momentum_manager.journalnotater.opret_journalnotat(
        borger=borger,
        sag=sag,
        hændelsesdato=datetime.now(timezone.utc),
        titel="Test journalnotat",
        tekst="Automatisk test-oprettet journalnotat",
        journaltype="Sagshændelse",
        kle_nummer="15.17.06",
        handlingsfacet="G01",
    )

    assert response is not None
    assert isinstance(response, dict)

def test_hent_filtrerede_journalnotater(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    alle = momentum_manager.journalnotater.hent_filtrerede_journalnotater(borger)
    assert isinstance(alle, list)

    # Små sider tvinger paginering; resultatet skal være det samme
    sideopdelt = momentum_manager.journalnotater.hent_filtrerede_journalnotater(borger, page_size=3)
    assert sorted(n["id"] for n in sideopdelt) == sorted(n["id"] for n in alle)

    tilflytning = momentum_manager.journalnotater.hent_filtrerede_journalnotater(
        borger, filtre={"types": ["022.570.000"]}
    )
    assert all(n["journalTypeCode"] == "022.570.000" for n in tilflytning)
