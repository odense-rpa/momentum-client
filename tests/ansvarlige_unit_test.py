# Unit-tests uden netværk for hent_sagsbehandlerhistorik, fjern_primaer_sagsbehandler og
# skift_primaer_sagsbehandler. Momentum erstattes af en falsk klient, så intet skrives til systemet.

import copy

import pytest

from momentum_client.functionality.borgere import BorgereClient, RelationsFejl

BORGER = {"id": "borger-1"}
PRIMAER = "aaaa"
SEKUNDAER = "bbbb"
KONTAKT = "cccc"
SUPPLERENDE = "dddd"
NY = "eeee"


class FakeResponse:
    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


def kontakt(id, actor, type, kode=None, navn=None, supplerende=None):
    return {
        "id": id, "actorId": actor, "type": type,
        "responsibilityTypeCode": kode, "responsibilityTypeName": navn,
        "supplementalCaseId": supplerende, "endDate": None,
    }


class FakeClient:
    """Simulerer searchContacts, responsibleCaseworkers og PUT responsibleactors."""

    def __init__(self, kontakter, historik, page_size=None, put_effekt=None):
        self.kontakter = kontakter
        self.historik = historik
        self.page_size = page_size
        self.puts = []
        self.put_effekt = put_effekt

    def post(self, endpoint, json=None, **kwargs):
        assert endpoint.endswith("/searchContacts")
        side = json["paging"]["pageNumber"]
        størrelse = self.page_size or json["paging"]["pageSize"]
        data = self.kontakter[side * størrelse:(side + 1) * størrelse]
        return FakeResponse({"data": data, "hasMore": (side + 1) * størrelse < len(self.kontakter)})

    def get(self, endpoint, **kwargs):
        assert "/responsibleCaseworkers/all/byCitizen/" in endpoint
        return FakeResponse(self.historik)

    def put(self, endpoint, json=None, **kwargs):
        self.puts.append(copy.deepcopy(json))
        if self.put_effekt:
            self.put_effekt(self, json)
        else:
            self._anvend(json)
        return FakeResponse({}, 200)

    def _anvend(self, body):
        """Som Momentum (antaget): erstatter borgerens egne relationer, supplerende sager bevares."""
        supplerende = [k for k in self.kontakter if k["supplementalCaseId"] is not None]
        gamle = {(k["actorId"], k["type"], k["responsibilityTypeCode"]): k for k in self.kontakter}
        nye = []
        for cw in body["caseworkers"]:
            if cw["role"] == 1:
                nye.append(gamle.get((cw["actorId"], 1, None)) or kontakt("ny-p", cw["actorId"], 1))
            for r in cw["responsibilities"]:
                nye.append(gamle.get((cw["actorId"], 0, r["responsibilityCode"]))
                           or kontakt("ny", cw["actorId"], 0, r["responsibilityCode"]))
        for pk in body["privateContactPersons"]:
            for kode in pk["responsibilityCodes"]:
                nye.append(gamle[(pk["actorId"], 2, kode)])
        self.kontakter = nye + supplerende


def standard_kontakter():
    return [
        kontakt("1", PRIMAER, 1),
        kontakt("2", SEKUNDAER, 0, "SEKUNDER_ANSVARLIG", "Sekundær ansvarlig"),
        kontakt("3", SEKUNDAER, 0, "MENTOR", "Mentor"),
        kontakt("4", KONTAKT, 2, "BISIDDER", "Bisidder"),
        kontakt("5", KONTAKT, 2, "PARTSREP", "Partsrepræsentant"),
        kontakt("6", SUPPLERENDE, 0, "OVRIG_ANSVARLIG", "Øvrig ansvarlig", supplerende="sag-1"),
    ]


def standard_historik():
    return [
        {"caseworkerId": PRIMAER, "role": 1, "responsibilityName": None, "showInJobnet": None, "endDate": None},
        {"caseworkerId": SEKUNDAER, "role": 0, "responsibilityName": "Sekundær ansvarlig", "showInJobnet": True, "endDate": None},
        {"caseworkerId": SEKUNDAER, "role": 0, "responsibilityName": "Mentor", "showInJobnet": None, "endDate": None},
    ]


def klient(**kwargs):
    fake = FakeClient(kwargs.pop("kontakter", standard_kontakter()), kwargs.pop("historik", standard_historik()), **kwargs)
    return BorgereClient(fake), fake


def test_body_grupperer_og_bevarer_alle_relationer():
    borgere, _ = klient()
    body = borgere._hent_responsibleactors_body(BORGER)
    assert body == {
        "caseworkers": [
            {"actorId": PRIMAER, "role": 1, "responsibilities": []},
            {"actorId": SEKUNDAER, "role": 0, "responsibilities": [
                {"responsibilityCode": "SEKUNDER_ANSVARLIG", "showInJobnet": True},
                {"responsibilityCode": "MENTOR", "showInJobnet": None},
            ]},
        ],
        "privateContactPersons": [{"actorId": KONTAKT, "responsibilityCodes": ["BISIDDER", "PARTSREP"]}],
    }


def test_body_henter_alle_sider():
    borgere, _ = klient(page_size=2)
    body = borgere._hent_responsibleactors_body(BORGER)
    assert len(body["privateContactPersons"][0]["responsibilityCodes"]) == 2


def test_ukendt_type_giver_fejl():
    borgere, fake = klient(kontakter=standard_kontakter() + [kontakt("9", "x", 7, "X")])
    with pytest.raises(RelationsFejl):
        borgere.fjern_primaer_sagsbehandler(BORGER)
    assert fake.puts == []


def test_manglende_ansvarskode_giver_fejl():
    borgere, fake = klient(kontakter=standard_kontakter() + [kontakt("9", "x", 0, None)])
    with pytest.raises(RelationsFejl):
        borgere.fjern_primaer_sagsbehandler(BORGER)
    assert fake.puts == []


def test_tvetydig_show_in_jobnet_giver_fejl():
    historik = standard_historik() + [
        {"caseworkerId": SEKUNDAER, "role": 0, "responsibilityName": "Mentor", "showInJobnet": True, "endDate": None}
    ]
    borgere, fake = klient(historik=historik)
    with pytest.raises(RelationsFejl):
        borgere.fjern_primaer_sagsbehandler(BORGER)
    assert fake.puts == []


def test_fjern_primaer():
    borgere, fake = klient()
    assert borgere.fjern_primaer_sagsbehandler(BORGER, actor_id=PRIMAER.upper()) is True
    assert [cw["actorId"] for cw in fake.puts[0]["caseworkers"]] == [SEKUNDAER]
    assert any(k["supplementalCaseId"] for k in fake.kontakter)


def test_fjern_primaer_forkert_actor_returnerer_false():
    borgere, fake = klient()
    assert borgere.fjern_primaer_sagsbehandler(BORGER, actor_id="andet") is False
    assert fake.puts == []


def test_fjern_primaer_uden_primaer_returnerer_false():
    borgere, fake = klient(kontakter=standard_kontakter()[1:])
    assert borgere.fjern_primaer_sagsbehandler(BORGER) is False
    assert fake.puts == []


def test_kontrol_fanger_tabt_supplerende_ansvarlig():
    def mister_supplerende(fake, body):
        FakeClient._anvend(fake, body)
        fake.kontakter = [k for k in fake.kontakter if k["supplementalCaseId"] is None]

    borgere, _ = klient(put_effekt=mister_supplerende)
    with pytest.raises(RelationsFejl, match="Kontrollen"):
        borgere.fjern_primaer_sagsbehandler(BORGER)


def test_skift_primaer():
    borgere, fake = klient()
    assert borgere.skift_primaer_sagsbehandler(BORGER, NY, nuvaerende_actor_id=PRIMAER) is True
    cws = fake.puts[0]["caseworkers"]
    assert {"actorId": NY, "role": 1, "responsibilities": []} in cws
    assert PRIMAER not in [cw["actorId"] for cw in cws]
    assert len(fake.puts[0]["privateContactPersons"][0]["responsibilityCodes"]) == 2


def test_skift_primaer_erstatter_nyes_andet_ansvar():
    borgere, fake = klient()
    assert borgere.skift_primaer_sagsbehandler(BORGER, SEKUNDAER) is True
    assert fake.puts[0]["caseworkers"] == [{"actorId": SEKUNDAER, "role": 1, "responsibilities": []}]


def test_skift_primaer_forkert_nuvaerende_returnerer_false():
    borgere, fake = klient()
    assert borgere.skift_primaer_sagsbehandler(BORGER, NY, nuvaerende_actor_id="andet") is False
    assert borgere.skift_primaer_sagsbehandler(BORGER, PRIMAER) is False
    assert fake.puts == []


def test_sagsbehandlerhistorik_sortering():
    historik = [
        {"caseworkerId": "afsluttet-gammel", "role": 1, "startDate": "2020-01-01T00:00:00", "endDate": "2021-01-01T00:00:00"},
        {"caseworkerId": "aktiv-uden-start", "role": "1", "startDate": None, "endDate": None},
        {"caseworkerId": "afsluttet-ny", "role": 1, "startDate": "2022-01-01T00:00:00+01:00", "endDate": "2024-01-01T00:00:00+01:00"},
        {"caseworkerId": "aktiv", "role": 1.0, "startDate": "2025-01-01T00:00:00", "endDate": None},
        {"caseworkerId": "sekundær", "role": 0, "startDate": "2026-01-01T00:00:00", "endDate": None},
    ]
    borgere, _ = klient(historik=historik)
    resultat = [p["caseworkerId"] for p in borgere.hent_sagsbehandlerhistorik(BORGER)]
    assert resultat == ["aktiv", "aktiv-uden-start", "afsluttet-ny", "afsluttet-gammel"]
    assert len(borgere.hent_sagsbehandlerhistorik(BORGER, kun_primaere=False)) == 5
