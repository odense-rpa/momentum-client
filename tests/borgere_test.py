# Fixtures are automatically loaded from conftest.py

import datetime
import os
from momentum_client.manager import MomentumClientManager


def test_hent_borger(momentum_manager: MomentumClientManager, test_cpr):
    # Test with a valid TEST CPR number
    response = momentum_manager.borgere.hent_borger(test_cpr)
    assert response is not None    

def test_hent_borger_ikke_fundet(momentum_manager: MomentumClientManager):
    # Test with a CPR number that does not exist
    response = momentum_manager.borgere.hent_borger("0000000000")
    assert response is None

def test_hent_borgere(momentum_manager: MomentumClientManager):
    filters = [
        {
            "customFilter": "",
            "fieldName": "targetGroupCode",
            "values": [
                "6.6",
            ]
        },
    ]
    response = momentum_manager.borgere.hent_borgere(filters)
    assert response is not None

# Test hent_markering med default markeringsnavn
def test_hent_markering(momentum_manager: MomentumClientManager):
    response = momentum_manager.borgere.hent_markering()
    assert response is not None

# Test hent_markering med et specifikt markeringsnavn
def test_hent_markering_specific(momentum_manager: MomentumClientManager):
    response = momentum_manager.borgere.hent_markering("1. fællessamtale i jobcentret gennemført")
    assert response is not None
    assert response.get("title") == "1. fællessamtale i jobcentret gennemført"

def test_opret_markering(momentum_manager: MomentumClientManager, test_cpr):
    # Test opret_markering med en gyldig markering
    markeringsnavn = "TEST - RPA TYRA ROBOT - TEST - BORGER"
    # IKKE COMMIT CPR-nummer i test
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    start_dato = datetime.date.today()

    response = momentum_manager.borgere.opret_markering(markeringsnavn, borger, start_dato)
    assert response is not None

    slettet_markering = momentum_manager.borgere.slet_markering(response["id"])
    assert slettet_markering is True

def test_afslut_markering(momentum_manager: MomentumClientManager, test_cpr):
    # IKKE COMMIT CPR-nummer i test
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    borgers_markeringer = momentum_manager.borgere.hent_markeringer(borger)
    slut_dato = datetime.datetime.today()

    test_markering = next((markering for markering in borgers_markeringer if markering['tag']['title'] == "Teknisk forlængelse - sygedagpenge" and markering['end'] is None), None)
    assert test_markering is not None

    afsluttet_markering = momentum_manager.borgere.afslut_markering(test_markering, slut_dato)
    assert afsluttet_markering is not None

def test_opret_notifikation(momentum_manager: MomentumClientManager, test_cpr):
    # IKKE COMMIT CPR-nummer i test
    borger = momentum_manager.borgere.hent_borger(test_cpr)  # TODO: Replace with actual test CPR
    start_dato = datetime.date.today()
    slut_dato = start_dato + datetime.timedelta(days=7)

    response = momentum_manager.borgere.opret_notifikation(
        borger=borger,
        titel="Test Notifikation",
        start_dato=start_dato,
        slut_dato=slut_dato,
        vigtighed_af_notifikation="info",
        beskrivelse="2025-08-18 2",
        synlig_i_header=True
    )
    assert response is not None

def test_opdater_borgers_ansvarlige_og_kontaktpersoner(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    response = momentum_manager.borgere.opdater_borgers_ansvarlige_og_kontaktpersoner(
        borger=borger,
        medarbejderid="476ebc9c-969d-424c-92f0-d582bf6176bb"
    )
    assert response is not None

def test_søg_mange_resultater(momentum_manager: MomentumClientManager):
    response = momentum_manager.momentum_client.søg(søgeterm="Odense", kategori="Company")
    assert response is not None

def test_søg_flere_resultater_end_batch_størrelse(momentum_manager: MomentumClientManager):
    response = momentum_manager.momentum_client.søg(søgeterm="Odense", kategori="Company", ønsket_antal=500)
    assert response is not None

def test_søg_et_resultat(momentum_manager: MomentumClientManager, test_cpr):
    response = momentum_manager.momentum_client.søg(søgeterm=test_cpr, kategori="Citizen")
    assert response is not None

def test_søg_ingen_resultater(momentum_manager: MomentumClientManager):
    response = momentum_manager.momentum_client.søg(søgeterm="DetteCprFindesIkke123", kategori="Citizen")
    assert response is not None

def test_hent_sagsbehandler(momentum_manager: MomentumClientManager):
    response = momentum_manager.borgere.hent_sagsbehandler("jakkw")
    assert response is not None

def test_hent_sagsbehandler_med_nul_resultat(momentum_manager: MomentumClientManager):
    response = momentum_manager.borgere.hent_sagsbehandler("jakfvdgfdgkw")
    assert response is None

def test_hent_ansvarlig_sagsbehandlere(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    ansvarlige_sagsbehandlere = momentum_manager.borgere.hent_ansvarlige_sagsbehandlere(borger)
    assert ansvarlige_sagsbehandlere is not None

def test_hent_aktive_sagsbehandlere(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    aktive_sagsbehandlere = momentum_manager.borgere.hent_aktive_sagsbehandlere(borger)
    assert aktive_sagsbehandlere is not None

def test_hent_alle_private_kontaktpersoner(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    private_kontaktpersoner = momentum_manager.borgere.hent_alle_private_kontaktpersoner(borger)
    assert private_kontaktpersoner is not None

def test_søg_specifik_privat_kontaktperson(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    specifik_kontaktperson = momentum_manager.borgere.søg_specifik_privat_kontaktperson(
        borger=borger, søgeterm="unik"
    )
    assert specifik_kontaktperson is not None

def test_hent_aktør(momentum_manager: MomentumClientManager):
    aktør = momentum_manager.borgere.hent_aktør("1d8b1069-4844-4f5d-90df-649676df1907")
    assert aktør is not None

def test_opret_privat_kontaktperson(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    kontaktperson = momentum_manager.borgere.opret_privat_kontaktperson(
        borger=borger,
        navn="Test Kontaktperson",
        email="test.kontaktperson@example.com",
        telefon="12345678"
    )
    assert kontaktperson is not None

def test_tilføj_privat_kontaktperson_til_borger(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    # Opret først en privat kontaktperson
    kontaktperson = momentum_manager.borgere.opret_privat_kontaktperson(
        borger=borger,
        navn="bbb",
        email="test.tilføj.kontaktperson@example.com",
        telefon="87654321"
    )
    assert kontaktperson is not None
    # Tilføj derefter kontaktpersonen til borgeren
    tilføjet_kontaktperson = momentum_manager.borgere.opdater_borgers_ansvarlige_og_kontaktpersoner(
        borger=borger,
        medarbejderid=kontaktperson["id"],
        medarbejderrolle="DUBU-sagsbehandler",
        privat_kontaktperson=True
    )
    assert tilføjet_kontaktperson is not None

def test_inaktiver_privat_kontaktperson(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    kontaktperson_navn = "bugge2"
    inaktiveret = momentum_manager.borgere.inaktiver_privat_kontaktperson(
        borger=borger,
        kontaktperson_navn=kontaktperson_navn
    )
    assert inaktiveret is True

def test_fjern_ansvarlig_eller_privat_kontaktperson(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    # sagsbehandler_navn = "bugge2 ugge2"
    email_der_skal_fjernes = "123@34325.dk"
    fjernet = momentum_manager.borgere.fjern_ansvarlig_eller_privat_kontaktperson(
        borger=borger,
        email=email_der_skal_fjernes
    )
    assert fjernet is True

def test_hent_uddannelser(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    uddannelser = momentum_manager.borgere.hent_uddannelser(borger)
    assert uddannelser is not None

def test_hent_målgrupper(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    målgrupper = momentum_manager.borgere.hent_målgrupper(borger)
    assert målgrupper is not None


def test_hent_relaterede_aktiviteter(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    response = momentum_manager.borgere.hent_relaterede_aktiviteter(borger)

    assert response is not None


def test_hent_sager(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    response = momentum_manager.borgere.hent_sager(borger)

    assert response is not None


def test_hent_brevskabelon(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    målgrupper = momentum_manager.borgere.hent_målgrupper(borger)
    assert målgrupper is not None

    målgruppe_liste = momentum_manager.borgere._to_list(målgrupper)
    aktive_målgrupper = [
        målgruppe
        for målgruppe in målgruppe_liste
        if isinstance(målgruppe, dict) and målgruppe.get("end") is None
    ]
    assert aktive_målgrupper

    aktiv_målgruppe = aktive_målgrupper[0]
    brevskabelonkode = "5.44"

    response = momentum_manager.borgere.hent_brevskabelon(brevskabelonkode, aktiv_målgruppe)

    assert response is not None
    assert response.get("code") == brevskabelonkode


def test_send_partshøring(momentum_manager: MomentumClientManager, test_cpr):
    # TODO - Ser dysfunktionel ud i edu - bør verificeres i prod. BP Fejler også, med production funktionel kode    
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    sager = momentum_manager.borgere.hent_sager(borger)
    assert sager is not None
    sag = sager[0]

    ansvarlig_sagsbehandlere = momentum_manager.borgere.hent_ansvarlige_sagsbehandlere(borger)
    assert ansvarlig_sagsbehandlere is not None
    ansvarlig_sagsbehandler = ansvarlig_sagsbehandlere[0]

    aktiviteter = momentum_manager.borgere.hent_relaterede_aktiviteter(borger)
    assert aktiviteter is not None
    aktivitet = aktiviteter[0]

    hændelsesdatoer = [datetime.datetime.now() - datetime.timedelta(days=1)]
    partshøringsfrist = datetime.datetime.now() + datetime.timedelta(days=7)
    begrundelse_for_partshøring = "Test begrundelse for partshøring"
    hændelsestype = "Udebliver fra samtale eller aktivitet"
    titel = "Test Partshøring"
    brevskabelonkode = "5.44"

    response = momentum_manager.borgere.send_partshøring(
        borger=borger,
        sag=sag,
        aktivitet=aktivitet,
        ansvarlig_sagsbehandler=ansvarlig_sagsbehandler,
        hændelsesdatoer=hændelsesdatoer,
        partshøringsfrist=partshøringsfrist,
        begrundelse_for_partshøring=begrundelse_for_partshøring,
        hændelsestype=hændelsestype,
        titel=titel,
        brevskabelonkode=brevskabelonkode
    )
    assert response is not None

def test_hent_tenant_id(momentum_manager: MomentumClientManager):
    response = momentum_manager.borgere.hent_tenant_id()

    assert isinstance(response, str)
    assert response


def test_hent_alle_brevskabeloner(momentum_manager: MomentumClientManager):
    response = momentum_manager.borgere.hent_alle_brevskabeloner()

    assert isinstance(response, list)
    assert all(isinstance(skabelon, dict) for skabelon in response)
    assert any(skabelon.get("displayName") == "11.1 Tomt brev" for skabelon in response)


def test_opret_brev(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    sagsbehandler = momentum_manager.momentum_client.søg("", "")
    assert sagsbehandler is not None

    response = momentum_manager.borgere.opret_brev(
        borger=borger,
        sagsbehandler=sagsbehandler[0],
        titel="Test brev",
        brevskabelonsnavn="11.1 Tomt brev",
    )
    assert response is not None


def test_send_brev(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    sagsbehandler = momentum_manager.momentum_client.søg("", "")
    assert sagsbehandler is not None

    sagsnavn = ""

    brev_id = momentum_manager.borgere.opret_brev(
        borger=borger,
        sagsbehandler=sagsbehandler[0],
        titel="Test brev",
        brevskabelonsnavn="11.1 Tomt brev",
    )
    assert brev_id is not None

    response = momentum_manager.borgere.send_brev(
        borger=borger,
        brev_id=brev_id,
        sagsnavn=sagsnavn,
    )
    assert response is not None


def test_hent_supplerendesager(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    response = momentum_manager.borgere.hent_supplerendesager(borger)
    assert response is not None


def test_hent_supplerendesagstyper(momentum_manager: MomentumClientManager):
    response = momentum_manager.borgere.hent_supplerendesagstyper()

    assert isinstance(response, list)
    assert all(isinstance(sagstype, dict) for sagstype in response)

def test_opret_supplerendesag(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    sagstype_navn = "Dedikeret vejledningssamtale om repatriering - diversesag"

    sagsbehandler = momentum_manager.borgere.hent_sagsbehandler("andja")
    assert sagsbehandler is not None

    # response = momentum_manager.borgere.opret_supplerendesag(borger, sagstype_navn, datetime.date.today() ,sagsbehandler)
    response = None
    assert response is not None
    assert response["name"] == sagstype_navn

def test_luk_supplerende_sag(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    supplerende_sager = momentum_manager.borgere.hent_supplerendesager(borger)
    assert supplerende_sager is not None

    supplerende_sag = next((sag for sag in supplerende_sager if sag["endDate"] is None), None)
    assert supplerende_sag is not None

    # response = momentum_manager.borgere.luk_supplerende_sag(borger, supplerende_sag, "Test luk", datetime.date.today())
    response = None
    assert response is not None


def test_opret_målgruppe(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    sagsbehandler = momentum_manager.borgere.hent_sagsbehandler("andja")
    assert sagsbehandler is not None

    målgruppe_kode = momentum_manager.taksonomier.find_taksonomi_kode("IY - Ingen ydelse")
    assert målgruppe_kode == "NB"

    start_dato = datetime.date.today() - datetime.timedelta(days=3)

    # response = momentum_manager.borgere.opret_målgruppe(
    #     borger=borger,
    #     målgruppe_kode=målgruppe_kode,
    #     start_dato=start_dato,
    #     sagsbehandler=sagsbehandler
    # )
    response = None
    assert response is not None

def test_luk_målgruppe(momentum_manager: MomentumClientManager, test_cpr):

    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    målgrupper = momentum_manager.borgere.hent_målgrupper(borger)
    assert målgrupper is not None

    målgruppe = next(
        (målgruppe for målgruppe in målgrupper if isinstance(målgruppe, dict) and målgruppe.get("end") is None),
        None
    )
    assert målgruppe is not None

    lukke_kode = momentum_manager.taksonomier.find_taksonomi_kode("Fejloprettet", "CLOSING_CAUSE_TYPE")
    assert lukke_kode == "CLOSING_CAUSE_FEJLOPRETTET"

    slut_dato = datetime.date.today() - datetime.timedelta(days=2)

    #response = momentum_manager.borgere.luk_målgruppe(borger, målgruppe, lukke_kode, "Test på test", slut_dato)
    response = None
    assert response is not None
    assert response["CLOSING_CAUSE_FEJLOPRETTET"] == lukke_kode

def test_hent_placeringer(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    placeringer = momentum_manager.borgere.hent_placeringer(borger)
    assert placeringer is not None

def test_hent_borgers_agendaer(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    agendaer = momentum_manager.borgere.hent_borgers_agendaer(borger)
    assert agendaer is not None
    assert isinstance(agendaer, list)

def test_hent_borger_agendaer_templates(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    templates = momentum_manager.borgere.hent_borger_agendaer_templates(borger)
    assert templates is not None
    assert isinstance(templates, list)

def test_tilføj_agenda_til_borger(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    templatenavn = "Dedikeret vejledningssamtale – repatriering"
    response = momentum_manager.borgere.tilføj_agenda_til_borger(borger, templatenavn)
    response = None
    assert response is not None


def test_hent_sygedagpenge_information(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    assert borger is not None

    sygedagpenge_information = momentum_manager.borgere.hent_sygedagpenge_information(borger)
    assert sygedagpenge_information is not None
    assert isinstance(sygedagpenge_information, list)


def test_hent_sagsbehandlerhistorik(momentum_manager: MomentumClientManager, test_cpr):
    borger = momentum_manager.borgere.hent_borger(test_cpr)
    historik = momentum_manager.borgere.hent_sagsbehandlerhistorik(borger)
    assert isinstance(historik, list)
    assert all(float(p["role"]) == 1 for p in historik)
    # Aktive ansvar står før afsluttede
    slut = [p["endDate"] is not None for p in historik]
    assert slut == sorted(slut)


def test_hent_sygedagpengeskema(momentum_manager: MomentumClientManager, test_cpr):
    import httpx
    import pytest

    borger = momentum_manager.borgere.hent_borger(test_cpr)
    sager = momentum_manager.borgere.hent_sygedagpenge_information(borger) or []
    if not sager:
        pytest.skip("Testborgeren har ingen sygedagpengesager")
    try:
        skema = momentum_manager.borgere.hent_sygedagpengeskema(borger, sager[0])
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            pytest.skip("Testborgerens sygedagpengesag har intet oplysningsskema")
        raise
    assert isinstance(skema, dict)
