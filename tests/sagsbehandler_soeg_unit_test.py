# Unit-tests uden netværk for søg(kun_kategori=...) og hent_sagsbehandler.

from momentum_client.client import MomentumClient
from momentum_client.functionality.borgere import BorgereClient

ALLE = ['Citizen', 'Company', 'ContactPerson', 'Caseworker', 'Offer', 'JobOrder', 'JobAd', 'Course']


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class FakeSøgeklient:
    """Simulerer POST /search: navne-træffere fylder første batch, medarbejderen kommer kun med ved Caseworker-filter."""

    def __init__(self, total=500, batches=None):
        self.kald = []
        self.total = total
        self.batches = batches

    def post(self, endpoint, json):
        assert endpoint == "/search"
        self.kald.append(dict(json))
        if self.batches is not None:
            idx = len(self.kald) - 1
            return FakeResponse({"totalCount": self.total, "results": self.batches[idx] if idx < len(self.batches) else []})
        if json["allowedCategories"] == ["Caseworker"]:
            return FakeResponse({"totalCount": 1, "results": [{"id": "m1", "description": "SANDE@odense.dk"}]})
        return FakeResponse({"totalCount": self.total, "results": [{"id": f"b{i}", "description": "Sander"} for i in range(200)]})


def søg(fake, **kwargs):
    return MomentumClient.søg(fake, **kwargs)


def test_søg_standard_bruger_alle_kategorier():
    fake = FakeSøgeklient(total=1)
    søg(fake, søgeterm="x", kategori="Company")
    assert fake.kald[0]["allowedCategories"] == ALLE


def test_søg_kun_kategori():
    fake = FakeSøgeklient()
    søg(fake, søgeterm="sande", kategori="Caseworker", kun_kategori=True)
    assert fake.kald[0]["allowedCategories"] == ["Caseworker"]


def test_søg_stopper_ved_tom_batch():
    fake = FakeSøgeklient(total=1000, batches=[[{"id": 1}] * 200, []])
    resultat = søg(fake, søgeterm="x", kategori="Citizen", ønsket_antal=0)
    assert len(resultat) == 200
    assert len(fake.kald) == 2


def test_hent_sagsbehandler_finder_navnelignende_initialer():
    fake = FakeSøgeklient()
    fake.søg = lambda **kw: MomentumClient.søg(fake, **kw)
    borgere = BorgereClient.__new__(BorgereClient)
    borgere._client = fake
    assert borgere.hent_sagsbehandler("sande") == {"id": "m1", "description": "SANDE@odense.dk"}


def test_hent_sagsbehandler_ingen_træf():
    fake = FakeSøgeklient()
    fake.søg = lambda **kw: []
    borgere = BorgereClient.__new__(BorgereClient)
    borgere._client = fake
    assert borgere.hent_sagsbehandler("sande") is None
