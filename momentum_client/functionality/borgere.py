from typing import Optional, List
import datetime
from enum import Enum
from httpx import HTTPStatusError
from momentum_client.client import MomentumClient


class RelationsFejl(RuntimeError):
    """
    Rejses af fjern_primaer_sagsbehandler og skift_primaer_sagsbehandler, når en ændring af borgerens
    ansvarlige ikke kan gennemføres sikkert, eller når kontrollen efter PUT'en viser andre forskelle end
    den forventede. Betyder aldrig "intet at gøre" (det returneres som False).
    """


class BorgereClient:
    def __init__(self, client: MomentumClient):
        self._client = client

    def _oversæt_hændelsestype_til_kode(self, borger: dict, hændelsestype: str) -> Optional[str]:
        # Fetch målgrupper for the citizen.
        målgrupper = self.hent_målgrupper(borger)
        if målgrupper is None:
            raise ValueError("Ingen målgrupper fundet for borgeren.")

        målgruppe_liste = self._to_list(målgrupper)
        aktive_målgrupper = [
            målgruppe
            for målgruppe in målgruppe_liste
            if isinstance(målgruppe, dict) and målgruppe.get("end") is None
        ]
        if not aktive_målgrupper:
            raise ValueError("Ingen aktiv målgruppe fundet for borgeren.")

        aktiv_målgruppe = aktive_målgrupper[0]
        målgruppe_kode = self._first_present(aktiv_målgruppe, ["targetGroupCode"])
        if målgruppe_kode == "6.6":
            taxonomi_svar = self._client.get("/taxonomies/SANCTION_CAUSE_EVENT_TYPES").json()
        else:
            taxonomi_svar = self._client.get("/taxonomies/SANCTION_CAUSE_EVENT_TYPES").json()        
        
        taksonomi_værdier = self._to_list(
            taxonomi_svar.get("taxons", taxonomi_svar) if isinstance(taxonomi_svar, dict) else taxonomi_svar
        )

        taksonomi_kode = None
        for værdi in taksonomi_værdier:
            if not isinstance(værdi, dict):
                continue
            if værdi.get("name") == hændelsestype:
                taksonomi_kode = værdi.get("code")
                if taksonomi_kode:
                    break

        # Fetch allowed values "/rules/" & [Borger.id].
        regler = self._client.get(f"/rules/{borger['id']}").json()
        tilladte_koder = []
        if isinstance(regler, dict):
            availability = regler.get("availability")
            if isinstance(availability, dict):
                tilladte_koder = self._to_list(availability.get("allowedSanctionCauseEventTypeCodes"))

        # Loop [Regler.availability.allowedSanctionCauseEventTypeCodes] and check against the taxonomy code.
        if taksonomi_kode and (not tilladte_koder or taksonomi_kode in tilladte_koder):
            return taksonomi_kode

        return None
    

    def hent_borger(self, cpr: str) -> Optional[dict]:
        """
        Fetch a citizen's data by their CPR number.

        :param cpr: Citizen's CPR number
        :return: Citizen data as a dictionary or None if not found
        """
        endpoint = f"citizens/find?cpr={cpr}"
        try:
            response = self._client.get(endpoint)
        except HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
        
        borger = response.json()

        endpoint = f"citizens/{borger["citizenId"]}"
        try:
            response = self._client.get(endpoint)
        except HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

        return response.json()
    
    def hent_borger_med_id(self, borger_id: str) -> Optional[dict]:
        """
        Fetch a citizen's data by their ID.

        :param borger_id: Citizen's ID
        :return: Citizen data as a dictionary or None if not found
        """
        endpoint = f"citizens/{borger_id}"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        
        return response.json()
    
    def hent_borgere(self, filters: List[dict], søgeterm = "*") -> Optional[dict]:
        """
        Hent borgere med angivne filtre og søgeterm.
        :param filters: Dictionary of filters to apply
        :param søgeterm: Search term to filter citizens. Default is * ("alle")
        :return: List of citizens matching the criteria or None if not found
        """
        endpoint = f"citizensearch"
        all_data = []
        page_number = 0
        has_more = True
        
        for _ in iter(int, 1):
            if not has_more:
                break
                
            json_body = {
                "filters": filters,
                "søgeterm": søgeterm,
                "paging": {
                    "pageNumber": page_number,
                    "pageSize": 1000
                }
            }
            try:
                response = self._client.post(endpoint, json=json_body)
            except HTTPStatusError as e:
                if e.response.status_code == 504:
                    raise TimeoutError("Forespørgslen timed out.")
                raise
            
            if response.status_code == 404:
                return None
            
            data = response.json()
            all_data.extend(data.get("data", []))
            has_more = data.get("hasMore", False)
            page_number += 1
        
        return {"data": all_data}
    
    def hent_markering(self, markeringsnavn = "ØF-JC-AC-IT-emnebank") -> Optional[dict]:
        """
        Hent specifik markering baseret på markeringsnavn.
        
        :param markeringsnavn: Navnet på markeringen
        :return: Markeringsdata som en Dict eller None hvis ikke fundet
        """

        endpoint = f"/tags"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        tags = response.json()
        ønsket_markering = next((tag for tag in tags if tag.get("title") == markeringsnavn), None)
        if ønsket_markering is None:
            return None
        return ønsket_markering
    
    def hent_markeringer(self, borger: dict) -> Optional[dict]:
        """
        Henter en borgers markeringer

        :param borger: Borgerens data som en Dict
        :return: Liste af markeringer som en Dict eller None hvis fejlet
        """
        endpoint = f"/tagassignments?referenceId={borger['id']}"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()

    def opret_markering(self, markeringsnavn: str, borger: dict, start_dato: datetime.date) -> Optional[dict]:
        """
        Opret en markering for en borger.
        
        :param markeringsnavn: Navnet på markeringen
        :param borger: Borgerens data som en Dict
        :param start_dato: Startdato for markeringen
        :return: Oprettet markering som en Dict eller None hvis fejlet
        """
        markering = self.hent_markering(markeringsnavn)
        if markering is None:
            raise ValueError(f"Markering '{markeringsnavn}' findes ikke.")
        
        body = {
            "createdAt": None,
            "updatedAt": None,
            "start": f"{start_dato}",
            "end": None,
            "tagId": markering["id"],
            "correctionComment": None,
            "attachmentsToAdd": [],
            "attachmentsToRemove": []
        }
        
        endpoint = f"/tagassignments?referenceId={borger['id']}"
        response = self._client.post(endpoint, json=body)

        if response.status_code == 404:
            return None
        return response.json() if response.status_code == 201 else None
    
    def slet_markering(self, markerings_id: str) -> bool:
        """
        Slet en markering baseret på markerings ID.

        :param markerings_id: ID'et for markeringen der skal slettes
        :return: True hvis markeringen blev slettet, ellers False
        """
        endpoint = f"/tagassignments/{markerings_id}/delete"
        response = self._client.post(endpoint)
        return response.status_code == 200
    
    def afslut_markering(self, markering: dict, slut_dato: datetime.date) -> Optional[dict]:
        """
        Afslutter en markering.

        :param Markering: den fulde markering som dict
        :param slut_dato: Slutdato for markeringen
        :return: Opdateret markering som dict eller None hvis fejlet
        """
        # Format slut_dato as yyyy-MM-ddT22:00:00Z
        formatted_slut_dato = slut_dato.strftime("%Y-%m-%dT22:00:00Z")

        body = {
            "tagId": f"{markering['tag']['id']}",
            "start": markering["start"],
            "end": f"{formatted_slut_dato}",
            "correctionComment": {
                "referenceId": f"{markering['id']}",
                "referenceType": None,
                "body": None,
                "title": None,
                "commentTypeCode": None
            },
            "attachmentsToAdd": [
            ],
            "attachmentsToRemove": [
            ]
        }

        endpoint = f"/tagassignments/{markering['id']}"
        response = self._client.put(endpoint, json=body)
        return response.json() if response.status_code == 200 else None
    
    def opret_notifikation(
        self,
        borger: dict,
        titel: str,
        start_dato: datetime.date,
        slut_dato: datetime.date,
        vigtighed_af_notifikation: str,
        beskrivelse: Optional[str] = None,
        synlig_i_header: bool = False
    ) -> Optional[dict]:
        """
        Create a notification for a citizen.

        :param borger: Citizen's data as a dictionary
        :param titel: Title of the notification
        :param start_dato: Start date of the notification
        :param slut_dato: End date of the notification
        :param vigtighed_af_notifikation: Importance level of the notification
        :param beskrivelse: Optional description of the notification
        :param synlig_i_header: Boolean flag indicating visibility in header
        :return: Created notification data as a dictionary or None if failed
        """
        godkendte_vigtigheder = {"info", "high", "low", "normal"}

        if vigtighed_af_notifikation not in godkendte_vigtigheder:
            raise ValueError(f"Ugyldig vigtighed: {vigtighed_af_notifikation}")

        body = {
            "referenceId": borger["citizenId"],
            "title": titel,
            "start": f"{start_dato}",
            "end": f"{slut_dato}",
            "alertSeverity": vigtighed_af_notifikation,
            "description": beskrivelse,
            "visibleInHeaderBar": synlig_i_header,
            "applicationContext" : 0,
            "attachmentIds": [
            ]
        }

        endpoint = f"/alerts"
        response = self._client.post(endpoint, json=body)
        return response.json() if response.status_code == 200 else None
    
    def opdater_borgers_ansvarlige_og_kontaktpersoner(
            self,
            borger: dict,
            medarbejderid: str,
            medarbejdertype: Optional[int] = 0,
            medarbejderrolle: str = "OVRIG_ANSVARLIG",
            privat_kontaktperson: bool = False
        ) -> Optional[dict]:
        """
        Opdaterer en borgers ansvarlige og kontaktpersoner.
        
        :param privat_kontaktperson: Flag som indikerer om det er en privat kontaktperson eller ej. Default er False.
        :param borger: Borgerens data som en Dict
        :param medarbejderid: Medarbejderens ID der skal påsættes borgeren

        :param medarbejdertype: Medarbejdertype er et tal, der giver typen:

            0 = Øvrige

            1 = Primære

        :param medarbejderrolle: Medarbejderrolle er den rolle der står i UI:

            "Øvrig ansvarlig": "OVRIG_ANSVARLIG",
            "Beskæftigelsessagsbehandler": "BESKAFTIGELSESSAGSBEHANDLER",
            "Anden aktør": "ANDEN_AKTOR",
            "Sanktionsteam": "74be96ca-5fd3-44c2-a951-cba7f3dc9c97",
            "Fastholdelseskonsulent": "CASEWORKER_RESPONSIBILITY_FASTHOLDELSESKONSULENT",
            "Jobkonsulent": "CASEWORKER_RESPONSIBILITY_JOBKONSULENT",
            "Kommunal udslusningskoordinator": "KOMMUNAL_UDSLUSNINGSKOORDINATOR",
            "Sekundær ansvarlig": "SEKUNDER_ANSVARLIG",
            "Leder": "LEDER",
            "Mentor": "MENTOR",
            "Personlig jobformidler": "PERSONLIG_JOBFORMIDLER",
            "Koordinerende sagsbehandler": "KOORDINERENDE_SAGSBEHANDLER",
            "Virksomhedskonsulent": "VIRKSOMHEDSKONSULENT",
            "Støtte-kontaktperson": "STØTTE-KONTAKTPERSON",
            "Ydelsesmedarbejder": "YDELSESMEDARBEJDER",
            "Tilbudsansvarlig": "TILBUDSANSVARLIG",
            "Uddannelsesvejleder": "UDDANNELSESVEJLEDER"

        pr 07/11/25 er listen opdateret - måske fuldent
        """

        if privat_kontaktperson == False:
            json_body = {
                "caseworkers": [
                    {
                    "actorId": f"{medarbejderid}",
                    "role": medarbejdertype,
                    "responsibilities": [
                        {
                        "responsibilityCode": f"{medarbejderrolle}",
                        "showInJobnet": None
                        }
                    ]
                    }
                ],
                "privateContactPersons": []
                }
        else:
            if medarbejderrolle == "Bisidder":
                private_responsibility_code = "0acce8a4-d610-4a97-9c57-5abd4d14ae80"
            elif medarbejderrolle == "Partsrepræsentant":
                private_responsibility_code = "fbe758a1-03aa-49c1-9ad5-27400b379cb7"
            elif medarbejderrolle == "Nexus-sagsbehandler":
                private_responsibility_code = "55a5c534-54b2-4f43-9ef9-ee535e10827a"
            else:  # DUBU-sagsbehandler
                private_responsibility_code = "a81ee47b-77a6-47f5-90dd-91bea366ea7f"
            json_body = {
                "caseworkers": [],
                "privateContactPersons": [
                    {
                    "actorId": f"{medarbejderid}",
                    "responsibilityCodes": [f"{private_responsibility_code}"]
                    }
                ]
                }

        # hent alle borgers caseworkers:
        endpoint = f"/responsibleCaseworkers/all/byCitizen/{borger['id']}"
        alle_caseworkers_json = self._client.get(endpoint).json()
        # filtrer de aktive caseworkers
        active_caseworkers = [
            item for item in alle_caseworkers_json
            if item.get("endDate") is None
        ]

        # Process caseworkers using the logic from C# code
        # original_json is json_body, caseworker_json is active_caseworkers
        caseworkers = json_body.get("caseworkers", [])
        private_contacts = json_body.get("privateContactPersons", [])
        
        # Responsibility name to code mapping
        responsibility_mapping = {
            "Øvrig ansvarlig": "OVRIG_ANSVARLIG",
            "Beskæftigelsessagsbehandler": "BESKAFTIGELSESSAGSBEHANDLER",
            "Anden aktør": "ANDEN_AKTOR",
            "Sanktionsteam": "74be96ca-5fd3-44c2-a951-cba7f3dc9c97",
            "Fastholdelseskonsulent": "CASEWORKER_RESPONSIBILITY_FASTHOLDELSESKONSULENT",
            "Jobkonsulent": "CASEWORKER_RESPONSIBILITY_JOBKONSULENT",
            "Kommunal udslusningskoordinator": "KOMMUNAL_UDSLUSNINGSKOORDINATOR",
            "Sekundær ansvarlig": "SEKUNDER_ANSVARLIG",
            "Leder": "LEDER",
            "Mentor": "MENTOR",
            "Personlig jobformidler": "PERSONLIG_JOBFORMIDLER",
            "Koordinerende sagsbehandler": "KOORDINERENDE_SAGSBEHANDLER",
            "Virksomhedskonsulent": "VIRKSOMHEDSKONSULENT",
            "Støtte-kontaktperson": "STØTTE-KONTAKTPERSON",
            "Ydelsesmedarbejder": "YDELSESMEDARBEJDER",
            "Tilbudsansvarlig": "TILBUDSANSVARLIG",
            "Uddannelsesvejleder": "UDDANNELSESVEJLEDER"
        }
        
        for item in active_caseworkers:
            actor_id = str(item["caseworkerId"])
            responsibility_name = str(item["responsibilityName"]).strip()  # Ensure it's a string and remove any leading/trailing whitespace
            
            # Handle private contact persons separately
            if responsibility_name in ["Bisidder", "Partsrepræsentant", "DUBU-sagsbehandler", "Nexus-sagsbehandler"]:
                private_contact_id = str(item["id"])  # Use "id" instead of "caseworkerId"
                if responsibility_name == "Bisidder": # KONTROLLÉR AT ID ER KORREKT - EDU & PROD DATA stemmer ikke overens nødvendigvis
                    private_responsibility_code = "0acce8a4-d610-4a97-9c57-5abd4d14ae80"
                elif responsibility_name == "Partsrepræsentant": 
                    private_responsibility_code = "6044f4f7-0731-48c3-aaa2-61a4181956c9"
                elif responsibility_name == "Nexus-sagsbehandler": 
                    private_responsibility_code = "55a5c534-54b2-4f43-9ef9-ee535e10827a"
                else:  # DUBU-sagsbehandler
                    private_responsibility_code = "a81ee47b-77a6-47f5-90dd-91bea366ea7f"
                
                private_contact = {
                    "actorId": private_contact_id,
                    "responsibilityCodes": [private_responsibility_code]
                }
                
                private_contacts.append(private_contact)
                continue  # Skip the rest of the loop since it's not a caseworker
            
            # Parse role as a floating-point value
            role_value = float(item["role"])
            role = 1 if role_value == 1.0 else 0
            
            new_caseworker = {
                "actorId": actor_id,
                "role": role
            }
            
            # Map responsibilityName to responsibilityCode
            responsibility_code = responsibility_mapping.get(responsibility_name, "OVRIG_ANSVARLIG")
            
            # Safely parse "showInJobnet" without exceptions
            show_in_jobnet = (
                item.get("showInJobnet") is not None and 
                isinstance(item["showInJobnet"], bool) and 
                item["showInJobnet"]
            )
            
            if role == 0:  # When role is 0
                responsibility_obj = {
                    "responsibilityCode": responsibility_code
                }
                
                # Only add showInJobnet if it's true
                if show_in_jobnet:
                    responsibility_obj["showInJobnet"] = True
                else:
                    responsibility_obj["showInJobnet"] = None
                
                new_caseworker["responsibilities"] = [responsibility_obj]
            else:  # When role is 1
                new_caseworker["responsibilities"] = []  # Empty responsibilities
            
            caseworkers.append(new_caseworker)
        
        # Update json_body with processed data
        json_body["caseworkers"] = caseworkers
        json_body["privateContactPersons"] = private_contacts        

        endpoint = f"/citizens/{borger['id']}/responsibleactors"
        response = self._client.put(endpoint, json=json_body)
        return response.json() if response.status_code == 200 else None
        
    def hent_sagsbehandler(self, initialer: str) -> Optional[dict]:
        """
        Hent sagsbehandler information baseret på medarbejderinitialer.

        :param initialer: Medarbejderens initialer
        :return: Sagsbehandler data som en Dict eller None hvis ikke fundet
        """
        
        # Søg kun blandt sagsbehandlere, så initialer der ligner navne (f.eks. "sande")
        # ikke drukner i borgere/virksomheder/kontaktpersoner.
        medarbejdere = self._client.søg(søgeterm=initialer, kategori="Caseworker", kun_active=True,
                                        ønsket_antal=10, kun_kategori=True)

        # Description indeholder "initialer"@odense.dk og bruges til at finde den korrekte medarbejder:
        mail = f"{initialer}@odense.dk".lower()
        return next((m for m in medarbejdere or [] if (m.get("description") or "").lower() == mail), None)
    
    def hent_ansvarlige_sagsbehandlere(self, borger: dict) -> Optional[List[dict]]:
        """
        Hent ansvarlige sagsbehandlere for en given borger.

        :param borger: Borgerens data som en Dict
        :return: Liste af ansvarlige sagsbehandlere som Dicts eller None hvis fejlet
        """
        endpoint = f"/responsibleCaseworkers/all/byCitizen/{borger['id']}"
        response = self._client.get(endpoint).json()
        if response is None:
            return None

        # behold kun aktive sagsbehandlere: caseworkerIsActive = 1, role = 1 og endDate = None
        aktive_sagsbehandlere = [
            item for item in response if item.get("caseworkerIsActive") == 1 and item.get("role") == 1 and item.get("endDate") is None
        ]
        return aktive_sagsbehandlere
    
    def hent_aktive_sagsbehandlere(self, borger: dict) -> Optional[List[dict]]:
        """
        Hent aktive sagsbehandlere for en given borger.

        :param borger: Borgerens data som en Dict
        :return: Liste af aktive sagsbehandlere som Dicts eller None hvis fejlet
        """
        endpoint_body = {
            "columns": ["name", "type", "responsibilityTypeCode", "startDate", "endDate", "mobile", "email", "supplementalCaseTypeId"],
            "paging": {"pageNumber": 0, "pageSize": 50},
            "sort": [
                {"fieldName": "sortableEndDate", "ascending": False},
                {"fieldName": "startDate", "ascending": False}
            ],
            "filters": [
                {
                    "fieldName" : "endDate",
                    "values" : [
                       None, None, "true"
                    ],
                }
            ],
            "searchFieldsDetails": [],
            "impersonateCaseworkerId": None,
            "term": ""
        }
        response = self._client.post(f"/citizens/{borger['id']}/searchContacts", json=endpoint_body).json()
        return response
    
    def hent_alle_private_kontaktpersoner(self, borger: dict) -> Optional[List[dict]]:
        """
        Hent alle private kontaktpersoner for en given borger.

        :param borger: Borgerens data som en Dict
        :return: Liste af private kontaktpersoner som Dicts eller None hvis fejlet
        """
        endpoint = f"/citizens/{borger['id']}/searchPrivateContacts"
        body = {"term":" ","paging":{"pageNumber":1,"pageSize":999}}
        response = self._client.post(endpoint, json=body).json()
        if response is None:
            return None

        return response
    
    def søg_specifik_privat_kontaktperson(self, borger: dict, søgeterm: str) -> Optional[dict]:
        """
        Hent en specifik privat kontaktperson for en given borger baseret på søgeterm.

        :param borger: Borgerens data som en Dict
        :param søgeterm: Søgeterm for kontaktpersonen
        :return: Kontaktperson data som en Dict eller None hvis ikke fundet
        """
        endpoint = f"/citizens/{borger['id']}/searchPrivateContacts"
        body = {"term": søgeterm, "paging": {"pageNumber": 1, "pageSize": 10}}
        response = self._client.post(endpoint, json=body).json()
        if response is None:
            return None

        return response
    
    def hent_specifik_privat_kontaktperson(self, borger: dict, kontaktperson_id: str) -> Optional[dict]:
        """
        Hent en specifik privat kontaktperson for en given borger baseret på kontaktperson ID.

        :param borger: Borgerens data som en Dict
        :param kontaktperson_id: Kontaktpersonens ID
        :return: Kontaktperson data som en Dict eller None hvis ikke fundet
        """
        endpoint = f"/citizens/{borger['id']}/privateContacts/{kontaktperson_id}"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()

    def hent_aktør(self, aktør_id: str) -> Optional[dict]:
        """
        Hent aktør information baseret på aktør ID.
        Aktør ID kan findes ved at bruge hent_sagsbehandler metoden.

        :param aktør_id: Aktørens ID
        :return: Aktør data som en Dict eller None hvis ikke fundet
        """
        endpoint = f"/actors/{aktør_id}/details"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()
    
    def opret_privat_kontaktperson(self, borger: dict,
                                    navn: str, email: str, telefon: str) -> Optional[dict]:
        """
        Opret en privat kontaktperson for en given borger.

        :param borger: Borgerens data som en Dict
        :param navn: Navn på kontaktpersonen
        :param email: Email på kontaktpersonen
        :param telefon: Telefonnummer på kontaktpersonen
        :return: Oprettet kontaktperson data som en Dict eller None hvis fejlet
        """
        endpoint = f"/citizens/{borger['id']}/privateContacts"
        json_body = {
            "email": {"email": email},
            "mobile": {"number": telefon, "isMobile": True},
            "phone": {"number": "", "isMobile": False},
            "address": {
                "street": "",
                "building": "",
                "suite": "",
                "postalCode": "",
                "city": "",
                "countryCode": None,
                "start": None,
                "end": None
            },
            "description": "",
            "isActive": False,
            "cpr": "",
            "name": navn,
            "citizenId": borger['id']
        }
        response = self._client.post(endpoint, json=json_body)
        return response.json() if response.status_code == 200 else None
    
    def _strukturér_privat_kontaktperson_data(self, kontaktperson_json: dict, borger: dict) -> dict:
        """
        Strukturer privat kontaktperson data til det korrekte format for API opdatering.
        
        :param kontaktperson_json: Den rå kontaktperson data fra API'et
        :param borger: Borgerens data som en Dict
        :return: Struktureret kontaktperson data klar til API opdatering
        """
        # Sørg for at vi har de nødvendige felter med fallback værdier
        structured_data = {
            "email": {
                "email": kontaktperson_json.get('email', {}).get('address', '') if isinstance(kontaktperson_json.get('email'), dict) else ""
            },
            "mobile": {
                "number": kontaktperson_json.get('mobile', {}).get('number', '') if isinstance(kontaktperson_json.get('mobile'), dict) else "",
                "isMobile": True
            },
            "phone": {
                "number": kontaktperson_json.get('phone', {}).get('number', '') if isinstance(kontaktperson_json.get('phone'), dict) else "",
                "isMobile": False
            },
            "address": {
                "street": kontaktperson_json.get('address', {}).get('street', '') if isinstance(kontaktperson_json.get('address'), dict) else "",
                "building": kontaktperson_json.get('address', {}).get('building', '') if isinstance(kontaktperson_json.get('address'), dict) else "",
                "suite": kontaktperson_json.get('address', {}).get('suite', '') if isinstance(kontaktperson_json.get('address'), dict) else "",
                "postalCode": kontaktperson_json.get('address', {}).get('postalCode', '') if isinstance(kontaktperson_json.get('address'), dict) else "",
                "city": kontaktperson_json.get('address', {}).get('city', '') if isinstance(kontaktperson_json.get('address'), dict) else "",
                "countryCode": kontaktperson_json.get('address', {}).get('countryCode') if isinstance(kontaktperson_json.get('address'), dict) else None,
                "start": kontaktperson_json.get('address', {}).get('start') if isinstance(kontaktperson_json.get('address'), dict) else None,
                "end": kontaktperson_json.get('address', {}).get('end') if isinstance(kontaktperson_json.get('address'), dict) else None
            },
            "description": kontaktperson_json.get('description', ''),
            "title": kontaktperson_json.get('title', ''),
            "isActive": kontaktperson_json.get('isActive', False),
            "cpr": kontaktperson_json.get('cpr', ''),
            "id": kontaktperson_json.get('id', ''),
            "name": kontaktperson_json.get('name', kontaktperson_json.get('displayName', '')),
            "citizenId": borger['id']
        }
        
        return structured_data
    
    def inaktiver_privat_kontaktperson(self, borger: dict, kontaktperson_navn: str) -> bool:
        """
        Inaktiver en privat kontaktperson for en given borger.

        :param borger: Borgerens data som en Dict
        :param kontaktperson_navn: Navnet på den private kontaktperson der skal inaktiveres
        :return: True hvis inaktivering lykkedes, ellers False
        """
        kontaktperson_data = self.søg_specifik_privat_kontaktperson(borger, kontaktperson_navn)
        kontaktperson_json = self.hent_specifik_privat_kontaktperson(borger, kontaktperson_data["data"][0]['id'])
        if kontaktperson_json is None:
            return False
        
        # Strukturer data til korrekt format
        structured_data = self._strukturér_privat_kontaktperson_data(kontaktperson_json, borger)
        structured_data['isActive'] = False  # Sæt til inaktiv
        
        endpoint = f"/citizens/{borger['id']}/privateContacts/{structured_data['id']}"
        response = self._client.put(endpoint, json=structured_data)
        return response.status_code == 200
    
    def fjern_ansvarlig_eller_privat_kontaktperson(self, borger: dict, email: str) -> bool:
        """
        Fjern en ansvarlig sagsbehandler eller privat kontaktperson fra en given borger.

        :param borger: Borgerens data som en Dict
        :param email: Emailen på den ansvarlige sagsbehandler eller private kontaktperson der skal fjernes
        :return: True hvis fjernelse lykkedes, ellers False
        """
        json_body = {
            "caseworkers": [],
            "privateContactPersons": []
        }
        
        # henter alle borgers aktive sagsbehandlere og private kontaktpersoner med tilhørende JSON
        endpoint_body = {
            "columns": ["name", "type", "responsibilityTypeCode", "startDate", "endDate",],
            "paging": {"pageNumber": 0, "pageSize": 50},
            "sort": [
                {"fieldName": "sortableEndDate", "ascending": False},
                {"fieldName": "startDate", "ascending": False}
            ],
            "filters": [
                {
                    "fieldName" : "endDate",
                    "values" : [
                       None, None, "true"
                    ],
                }
            ],
            "searchFieldsDetails": [],
            "impersonateCaseworkerId": None,
            "term": ""
        }
        alle_borgers_sagsbehandlere_og_private_kontaktpersoner = self._client.post(f"/citizens/{borger['id']}/searchContacts", json=endpoint_body).json()

        # hvis sagsbehandler["type"] == 2, så er det en private. Ellers er det en caseworker:
        for item in alle_borgers_sagsbehandlere_og_private_kontaktpersoner["data"]:
            # Skip personen der skal fjernes
            if item.get("email", "").lower().strip() == email.lower().strip():
                continue  # Spring denne person over - den bliver ikke tilføjet til json_body
            if item.get("supplementalCaseName") is not None:
                continue  # Spring denne person over - den bliver ikke tilføjet til json_body
            if item.get("type") == 2:  # Privat kontaktperson
                json_body["privateContactPersons"].append({
                    "actorId": str(item.get("actorId")),
                    "responsibilityCodes": [item.get("responsibilityTypeCode")]
                })
            else:  # Sagsbehandler
                # Determine responsibilities based on type
                if item.get("type") == 1:
                    responsibilities = []
                else:
                    responsibilities = [
                        {
                            "responsibilityCode": item.get("responsibilityTypeCode"),
                            "showInJobnet": None
                        }
                    ]
                
                json_body["caseworkers"].append({
                    "actorId": str(item.get("actorId")),
                    "role": 1 if float(item.get("type", 0)) == 1.0 else 0,
                    "responsibilities": responsibilities
                })

        # alle_borgers_sagsbehandlere_og_private_kontaktpersoner = self.hent_aktive_sagsbehandlere(borger)

        endpoint = f"/citizens/{borger['id']}/responsibleactors"
        response = self._client.put(endpoint, json=json_body)
        return response.status_code == 200

    def hent_personvisitationstatus(self, borger: dict) -> Optional[dict]:
        """
        Hent en borgers personvisitationstatus.

        :param borger: Borgerens data som en Dict
        :return: Personvisitationstatus som en Dict eller None hvis fejlet
        """
        endpoint = f"/citizen/{borger['id']}/personvisitationstatus"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()
    

    def hent_jobsøgningsdefinition(self, borger: dict) -> Optional[dict]:
        """
        Hent en borgers jobsøgningsdefinition.

        :param borger: Borgerens data som en Dict
        :return: Jobsøgningsdefinition som en Dict eller None hvis fejlet
        """
        endpoint = f"/citizens/{borger['id']}/jobSearchDefinition"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()
    

    def hent_joblog(self, borger: dict) -> Optional[dict]:
        """
        Hent en borgers joblog.

        :param borger: Borgerens data som en Dict
        :return: Joblog som en Dict eller None hvis fejlet
        """
        endpoint = f"/citizens/{borger['id']}/joblog"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()
    
    def hent_uddannelser(self, borger: dict) -> Optional[dict]:
        """
        Hent en borgers uddannelser.

        :param borger: Borgerens data som en Dict
        :return: Uddannelser som en Dict eller None hvis fejlet
        """
        endpoint = f"/citizens/{borger['id']}/cvs/"
        response = self._client.get(endpoint)
        if response.status_code in (404, 204):
            return None
        # vi er kun interesseret i uddannelserne:
        uddannelser = response.json().get("educations", [])
        return uddannelser

    def hent_målgrupper(self, borger: dict) -> Optional[dict]:
        """
        Hent en borgers målgrupper.

        :param borger: Borgerens data som en Dict
        :return: Målgrupper som en Dict eller None hvis fejlet
        """
        endpoint = f"/classifications/{borger['id']}"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()

    def hent_relaterede_aktiviteter(self, borger: dict) -> Optional[dict]:
        """
        Hent en borgers relaterede aktiviteter.

        :param borger: Borgerens data som en Dict
        :return: Relaterede aktiviteter som en Dict eller None hvis fejlet
        """
        endpoint = f"/citizens/{borger['id']}/consultationHearing/relatedActivities"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()

    def hent_sager(self, borger: dict, aktive: bool = True) -> Optional[dict]:
        """
        Hent en borgers sager.

        :param borger: Borgerens data som en Dict
        :return: Sager som en Dict eller None hvis fejlet
        """
        endpoint = f"/cases/citizens/{borger['id']}/case-periods?activeOnly={str(aktive).lower()}"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()
    
    def hent_supplerendesager(self, borger: dict) -> Optional[dict]:
        endpoint = f"/citizens/{borger['id']}/supplemental-cases"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()

    def hent_supplerendesagstyper(self) -> list[dict]:
        endpoint = "/supplemental-case-types?activeOnly=true"
        respone = self._client.get(endpoint)

        return respone.json()

    def opret_supplerendesag(
        self,
        borger: dict,
        supplerende_sag_navn: str,
        start_dato: datetime.date,
        sagsbehandler: dict,
        private_kontaktpersoner: Optional[List[dict]] = None,
    ) -> Optional[dict]:
        """
        Opret en supplerende sag for en borger.

        :param borger: Borgerens data som en Dict
        :param supplerende_sag_type_id: ID for typen af supplerende sag (supplementalCaseTypeId)
        :param start_dato: Startdato for den supplerende sag. Sendes til Momentum som dagen før kl. 22:00.
        :param sagsbehandler: Ansvarlig sagsbehandler som en Dict
        :param ansvarsomraade_kode: Valgfri responsibilityCode for den ansvarlige sagsbehandler
        :param vis_i_jobnet: Valgfrit flag for om ansvarsområdet skal vises i Jobnet
        :param private_kontaktpersoner: Valgfri liste af Dicts med "actorId" og "responsibilityCodes"
        :return: Oprettet supplerende sag som en Dict eller None hvis fejlet
        """

        sagstyper = self.hent_supplerendesagstyper()

        supplerende_sag_type = next((sagstype for sagstype in sagstyper if sagstype["name"] == supplerende_sag_navn), None)

        if supplerende_sag_type is None:
            raise ValueError("Supplerendesagstype ikke fundet")

        body = {
            "supplementalCaseTypeId": supplerende_sag_type["id"],
            "startDate": self._format_dagen_før_kl_22(start_dato),
            "responsibleCaseworkers": [
                {
                    "actorId": sagsbehandler["id"],
                    "role": 1,
                    "responsibilities": []
                }
            ],
            "privateContactPersons": private_kontaktpersoner if private_kontaktpersoner is not None else [],
        }

        endpoint = f"/citizens/{borger['id']}/supplemental-cases"
        response = self._client.post(endpoint, json=body)
        return response.json() if response.status_code in (200, 201) else None

    def luk_supplerende_sag(self, borger: dict, supplerende_sag: dict, kommentar: str, slutdato: datetime.date) -> dict:

        body = {
            "endDate": self._format_dagen_før_kl_22(slutdato),
            "comment": kommentar,
        }

        endpoint = f"/citizens/{borger['id']}/supplemental-cases/{supplerende_sag['id']}/close"
        response = self._client.put(endpoint, json=body)
        return response.json()
    
    @staticmethod
    def _to_list(value) -> list:
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [value]

    @staticmethod
    def _first_present(source: dict, keys: list[str], default=None):
        for key in keys:
            if key in source and source[key] is not None:
                return source[key]
        return default

    @staticmethod
    def _format_momentum_datetime(value: datetime.datetime, hour: int) -> str:
        return value.strftime(f"%Y-%m-%dT{hour:02d}:00:00.000Z")

    @staticmethod
    def _format_dagen_før_kl_22(dato: datetime.date) -> str:
        dagen_før = dato - datetime.timedelta(days=1)
        return dagen_før.strftime("%Y-%m-%dT22:00:00.000Z")

    def _extract_address_id(self, borger: dict) -> str:
        contact_information = self._first_present(
            borger,
            ["contactInformation", "contactinfo", "contact"],
            {},
        )
        if not isinstance(contact_information, dict):
            raise ValueError("Borger mangler contactInformation til afsendelse af partshøring.")

        temporary_address = self._first_present(
            contact_information,
            ["temporaryAddress", "tempAddress"],
        )
        primary_address = self._first_present(
            contact_information,
            ["primaryAddress", "address"],
        )

        selected_address = temporary_address or primary_address
        if not isinstance(selected_address, dict):
            raise ValueError("Borger mangler gyldig adresse til afsendelse af partshøring.")

        address_id = self._first_present(selected_address, ["id", "addressId"])
        if not address_id:
            raise ValueError("Borgerens adresse mangler id til afsendelse af partshøring.")

        return address_id

    def hent_brevskabelon(self, brevskabelonkode: str, aktiv_målgruppe: dict) -> dict:
        målgruppe_kode = self._first_present(
            aktiv_målgruppe,
            ["targetGroupCode"],
        )
        if not målgruppe_kode:
            raise ValueError("Aktiv målgruppe mangler targetGroupCode til afsendelse af partshøring.")

        endpoint = (
            f"/messages/lettertemplates?codes={målgruppe_kode}"
            "&tags=ConsultationHearingWithOffer"
            "&excludedTags=DynamicDocument"
            "&excludedTags=Jobmatch"
            "&excludedTags=AttachPDFWithJobs"
        )
        templates = self._client.get(endpoint).json()        

        filtrerede_templates = [
            template
            for template in templates
            if isinstance(template, dict)
            and template["code"] == brevskabelonkode
        ]

        if målgruppe_kode:
            templates_med_målgruppe = [
                template
                for template in filtrerede_templates
                if any(tg.startswith(målgruppe_kode) for tg in template.get("targetGroups", []))
            ]
            if templates_med_målgruppe:
                filtrerede_templates = templates_med_målgruppe

        if not filtrerede_templates:
            raise ValueError(f"Ingen brevskabelon fundet for kode: {brevskabelonkode}.")

        return filtrerede_templates[0]

    def hent_alle_brevskabeloner(self) -> list[dict]:
        """
        Hent alle brevskabeloner.

        :return: Liste af brevskabeloner som Dicts med felterne id, displayName, code,
            type, customTemplate, tags og targetGroups
        """
        endpoint = "/messages/lettertemplates"

        response = self._client.get(endpoint)

        return response.json()

    def hent_tenant_id(self) -> str:
        """
        Hent tenantId til brug i f.eks. oprettelse af breve.
        Borgeren har ikke et tenantId, så der bruges municipalityId fra /tenants.

        :return: tenantId som en streng
        """
        tenants = self._client.get("/tenants").json()
        if not tenants:
            raise ValueError("Ingen tenants fundet.")

        return str(tenants[0]["municipalityId"])

    def opret_brev(
        self,
        borger: dict,
        sagsbehandler: dict,
        titel: str,
        brevskabelonsnavn: str,
        booking_id: Optional[str] = None,
        fravær_id: Optional[str] = None,
        auto_send: Optional[dict] = None,
    ) -> Optional[str]:
        """
        Opret et brev til en borger.

        :param borger: Borgerens data som en Dict
        :param sagsbehandler: Afsender (sagsbehandler) som en Dict
        :param titel: Brevets titel
        :param brevskabelonsnavn: Navnet (displayName) på brevskabelonen, fx "11.1 Tomt brev"
        :param booking_id: Valgfrit bookingId
        :param fravær_id: Valgfrit absenceId
        :param auto_send: Valgfri autoSendLetterModel med "letterId", "channelId", "caseId" og "delaySendHours"
        :return: Det oprettede brevs ID som en streng eller None hvis fejlet
        """
        brevskabelon = next(
            (
                skabelon
                for skabelon in self.hent_alle_brevskabeloner()
                if isinstance(skabelon, dict) and skabelon.get("displayName") == brevskabelonsnavn
            ),
            None,
        )
        if brevskabelon is None:
            raise ValueError(f"Ingen brevskabelon fundet med navn: {brevskabelonsnavn}.")

        tenant_id = self.hent_tenant_id()

        body = {
            "recipientId": borger["id"],
            "senderId": sagsbehandler["id"],
            "title": titel,
            "templateCode": brevskabelon["code"],
            "bookingId": booking_id,
            "absenceId": fravær_id,
            "autoSendLetterModel": auto_send,
            "tenantId": tenant_id,
        }

        response = self._client.post("/workflow/letters", json=body)
        return response.json() if response.status_code in (200, 201) else None

    def send_brev(self, borger: dict, brev_id: str, sagsnavn: str) -> Optional[dict]:
        """
        Send et allerede oprettet brev.

        Brevet sendes en time efter kaldet.

        :param borger: Borgerens data som en Dict. Bruges til at finde sagen og adressen
        :param brev_id: ID'et på det oprettede brev (returneret af opret_brev)
        :param sagsnavn: Navnet på sagen. Matches mod sagens name, ellers caseCode
        :return: Svaret fra Momentum som en Dict eller None hvis fejlet
        """
        sager = self.hent_sager(borger, aktive=False) or []
        sag = next((s for s in sager if s.get("name") == sagsnavn), None)
        if sag is None:
            sag = next((s for s in sager if s.get("caseCode") == sagsnavn), None)
        if sag is None:
            raise ValueError(f"Ingen sag fundet med navn: {sagsnavn}.")

        adresse_id = self._extract_address_id(borger)

        afsendelsestidspunkt = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
        body = {
            "caseId": sag["id"],
            "delayedSendAt": afsendelsestidspunkt.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        }

        response = self._client.post(f"/messages/{brev_id}/send/{adresse_id}", json=body)
        if response.status_code not in (200, 201, 204):
            return None
        return response.json() if response.content else {}


    def send_partshøring(self, borger: dict, sag: dict, aktivitet: dict, ansvarlig_sagsbehandler: dict, hændelsesdatoer: list[datetime.datetime], partshøringsfrist: datetime.datetime, begrundelse_for_partshøring: str, hændelsestype: str, titel: str, brevskabelonkode: str) -> Optional[dict]:
        if not hændelsesdatoer:
            raise ValueError("Der skal angives mindst én hændelsesdato.")

        målgrupper = self.hent_målgrupper(borger)
        if målgrupper is None:
            raise ValueError("Ingen målgrupper fundet for borgeren.")

        målgruppe_liste = self._to_list(målgrupper)
        aktive_målgrupper = [
            målgruppe
            for målgruppe in målgruppe_liste
            if isinstance(målgruppe, dict) and målgruppe.get("end") is None
        ]
        if not aktive_målgrupper:
            raise ValueError("Ingen aktiv målgruppe fundet for borgeren.")
        
        brevskabelon = self.hent_brevskabelon(brevskabelonkode, aktive_målgrupper[0])
        hændelsestype_kode = self._oversæt_hændelsestype_til_kode(borger, hændelsestype)
        adresse_id = self._extract_address_id(borger)

        hændelsestitel = titel if hændelsestype == "Andet" else hændelsestype
        regular_negative_events = [
            {
                "activityId": aktivitet["relatedEntityId"],
                "citizenId": borger["id"],
                "description": begrundelse_for_partshøring,
                "eventTypeCode": hændelsestype_kode,
                "startDate": self._format_momentum_datetime(hændelsesdato, hour=21),
                "title": hændelsestitel,
            }
            for hændelsesdato in hændelsesdatoer
        ]

        payload = {
            "letterMessage": {
                "context": {
                    "caseId": sag["id"],
                },
                "messageRecipientType": 0,
                "processEmptyMergeFields": True,
                "recipientId": borger["id"],
                "tags": brevskabelon["tags"],
                "templateCode": brevskabelon["code"],
                "templateDisplayName": brevskabelon["displayName"],                    
                "templateId": brevskabelon["id"],
                "templateType": brevskabelon["type"],
                "title": brevskabelon["displayName"]
            },
            "consultationHearing": {
                "activityId": aktivitet["relatedEntityId"],
                "citizenId": borger["id"],
                "deadline": self._format_momentum_datetime(partshøringsfrist, hour=22),
                "eventTypeCode": hændelsestype_kode,
                "reason": begrundelse_for_partshøring,
                "regularNegativeEvents": regular_negative_events,
                "relatedNegativeEvents": [],
                "responsibleCaseworkerId": ansvarlig_sagsbehandler["id"],
                "title": hændelsestitel,
            }
        }

        endpoint = f"/rpa/consultation-hearing/{borger['id']}/with-letter/{ansvarlig_sagsbehandler['id']}"
        create_response = self._client.post(endpoint, json=payload).json()

        letter_id = self._first_present(create_response, ["letterId"])
        if letter_id:
            send_endpoint = f"/messages/{letter_id}/send/{adresse_id}"
            send_response = self._client.post(send_endpoint, json={
                    "caseId": sag["id"],
                    "senderId": ansvarlig_sagsbehandler["id"] 
                }).json()
            return {
                "consultationHearing": create_response,
                "messageSend": send_response,
            }

        return create_response
    
    def opret_målgruppe(
        self,
        borger: dict,
        målgruppe_kode: str,
        start_dato: datetime.date,
        sagsbehandler: dict,
        slut_dato: Optional[datetime.date] = None,
        asylprofil: Optional[dict] = None,
    ) -> Optional[dict]:
        """
        Opret en målgruppe (classification) for en borger.

        :param borger: Borgerens data som en Dict
        :param målgruppe_kode: Målgruppens kode (targetGroupCode), ikke navet på målgruppen. 
        :param start_dato: Startdato for målgruppen. Sendes til Momentum som dagen før kl. 22:00.
        :param sagsbehandler: Ansvarlig sagsbehandler som en Dict. Momentum kræver en ansvarlig
            sagsbehandler ved oprettelse af målgruppe, selvom det ikke fremgår af dokumentationen.
        :param slut_dato: Valgfri slutdato for målgruppen. Sendes til Momentum som dagen før kl. 22:00.
        :param person_kategori_kode: Valgfri personCategoryCode
        :param tilmelding: Valgfri enrollment-data som en Dict. Hvis ikke angivet benyttes standardværdier.
        :param asylprofil: Valgfri asylumProfile-data som en Dict. Hvis ikke angivet benyttes standardværdier.
        :return: Oprettet målgruppe som en Dict eller None hvis fejlet
        """

        body = {
            "start": self._format_dagen_før_kl_22(start_dato),
            "end": self._format_dagen_før_kl_22(slut_dato) if slut_dato is not None else None,
            "targetGroupCode": målgruppe_kode,
            "context":{
                "process_type": "1"
            },
            "asylumProfile": asylprofil if asylprofil is not None else {
                "asylumTransitionDate": None,
            },
            "responsibleActors": [
                {
                    "actorId": sagsbehandler["id"],
                    "role": 1,
                    "responsibilities": []
                }
            ],
            "responsiblePrivateContacts": [],
        }

        endpoint = f"/classifications/{borger['id']}"
        response = self._client.post(endpoint, json=body)
        return response.json() if response.status_code in (200, 201) else None

    def luk_målgruppe(self, borger: dict, målgruppe: dict, lukke_kode: str, begrundelse: str, slut_dato: datetime.date) -> Optional[dict]:
        """
        Luk en borgers målgruppe, også kaldet en visitation.

        :param borger: Borgeren målgruppen tilhører
        :param målgruppe: Målgruppen der skal lukkes
        :param lukke_kode: Taksonomikode for lukkeårsag
        :param begrundelse: Begrundelse for lukningen
        :param slut_dato: Slutdato for målgruppen
        :return: Den lukkede målgruppe som en Dict eller None hvis lukning fejlede
        """

        body = {
            "closingReasonCode": lukke_kode,
            "closingDate": self._format_dagen_før_kl_22(slut_dato),
            "comment": begrundelse
        }

        endpoint = f"/citizens/{borger['id']}/classifications/{målgruppe['id']}/close"
        response = self._client.put(endpoint, json=body)
        return response.json() if response.status_code in (200, 201) else None

    def hent_placeringer(self, borger: dict) -> Optional[list]:
        """
        Hent en borgers placeringer.

        :param borger: Borgeren hvis placeringer skal hentes
        :return: En liste over placeringer eller None hvis hentning fejlede
        """
        endpoint = f"/placements/{borger['id']}"
        response = self._client.get(endpoint)
        return response.json() if response.status_code == 200 else None

    def hent_borgers_agendaer(self, borger: dict) -> Optional[list[dict]]:
        endpoint = f"/agendas/reference/{borger["id"]}"

        response = self._client.get(endpoint)
        return response.json() if response.status_code == 200 else None

    def hent_borger_agendaer_templates(self, borger: dict) -> Optional[List[dict]]:
        endpoint = f"/agenda-templates/citizens/{borger["id"]}"

        response = self._client.get(endpoint)
        return response.json() if response.status_code == 200 else None

    def tilføj_agenda_til_borger(self, borger: dict, agendanavn: str) -> dict:
        """
        Tilføjer en agenda til borgeren ud fra navnet på agenda-templaten.
        Returnerer den eksisterende agenda hvis borgeren allerede har den.
        Kaster ValueError hvis templaten ikke er tilgængelig på borgeren.
        Kaster httpx.HTTPStatusError hvis oprettelsen fejler.
        """
        def navn(item: dict) -> str:
            return (item.get("name") or item.get("title") or "").strip().lower()

        agendanavn = agendanavn.strip().lower()

        nuværende_agendaer = self.hent_borgers_agendaer(borger) or []
        for agenda in nuværende_agendaer:
            if navn(agenda) == agendanavn:
                return agenda

        templates = self.hent_borger_agendaer_templates(borger) or []
        template = next((t for t in templates if navn(t) == agendanavn), None)
        if template is None:
            raise ValueError(f"Agenda-template '{agendanavn}' er ikke tilgængelig på borgeren.")

        endpoint = f"/agendas/reference/{borger['id']}/agenda-template/{template['id']}"
        response = self._client.post(endpoint)
        return response.json()

    def hent_sygedagpenge_information(self, borger: dict) -> Optional[list]:
        """
        Hent en borgers sygedagpenge information.

        :param borger: Borgeren hvis sdp-info skal hentes
        :return: En liste over sdp-informationer eller None hvis hentning fejlede
        """
        endpoint = f"/citizens/{borger['id']}/sicknessbenefits"
        response = self._client.get(endpoint)
        return response.json() if response.status_code == 200 else None

    def hent_sygedagpengeskema(self, borger: dict, sygedagpengesag: dict) -> dict:
        """
        Hent borgerens oplysningsskema for en sygedagpengesag.

        :param borger: Borgerens data som en Dict (fra hent_borger)
        :param sygedagpengesag: En post fra hent_sygedagpenge_information(borger)
        :return: Skemaet som en Dict (bl.a. placeOfTreatment, lastAbsenceDate, expectedRecoveryWithin26Weeks)
        :raises httpx.HTTPStatusError: Ved andet end status 2xx, fx 404 hvis sagen ikke har et skema
        """
        endpoint = f"/citizens/{borger['id']}/sicknessbenefits/{sygedagpengesag['id']}/form"
        response = self._client.get(endpoint)
        response.raise_for_status()
        return response.json()

    # ------------------------------------------------------------------------------------------
    # Sagsbehandlerhistorik og primær sagsbehandler
    # ------------------------------------------------------------------------------------------

    @staticmethod
    def _er_primaer_rolle(role) -> bool:
        try:
            return float(role) == 1
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _tidsstempel(value: Optional[str]) -> Optional[float]:
        if not value:
            return None
        dt = datetime.datetime.fromisoformat(value)
        if dt.tzinfo is not None:
            dt = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return (dt - datetime.datetime(1970, 1, 1)).total_seconds()

    def hent_sagsbehandlerhistorik(self, borger: dict, kun_primaere: bool = True) -> list[dict]:
        """
        Hent borgerens sagsbehandlere, både aktive og afsluttede ansvar.

        Samme kald som hent_ansvarlige_sagsbehandlere, men uden filteret på aktive.
        Sorteret med den seneste først:
          1. Aktive ansvar (endDate er null), indbyrdes efter startDate, nyeste først.
          2. Afsluttede ansvar efter endDate, nyeste først, ved lighed efter startDate.
        En post uden startDate sorteres sidst i sin gruppe.

        Endpointet returnerer kun borgerens egne ansvarlige, ikke ansvarlige på supplerende sager
        (afprøvet i edu, december 2026).

        :param borger: Borgerens data som en Dict (fra hent_borger)
        :param kun_primaere: Behold kun poster med role == 1 (primær sagsbehandler)
        :return: Liste af poster med bl.a. caseworkerId, caseworkerFullName, role, startDate, endDate
        """
        endpoint = f"/responsibleCaseworkers/all/byCitizen/{borger['id']}"
        poster = self._client.get(endpoint).json() or []

        if kun_primaere:
            poster = [p for p in poster if self._er_primaer_rolle(p.get("role"))]

        def sorteringsnøgle(post: dict):
            start = self._tidsstempel(post.get("startDate"))
            slut = self._tidsstempel(post.get("endDate"))
            start_nøgle = (start is None, -(start or 0))
            if slut is None:
                return (0, 0, *start_nøgle)
            return (1, -slut, *start_nøgle)

        return sorted(poster, key=sorteringsnøgle)

    def _hent_relationer(self, borger: dict, max_sider: int = 20) -> list[dict]:
        """
        Hent alle borgerens aktive ansvarlige og private kontaktpersoner fra searchContacts
        (alle sider), normaliseret til:
        {"id", "actorId", "type", "responsibilityTypeCode", "responsibilityTypeName",
         "supplementalCaseId", "showInJobnet"}

        showInJobnet hentes fra /responsibleCaseworkers/all/byCitizen for sagsbehandlere med andet
        ansvar end primær (type 0) uden for supplerende sager, da searchContacts ikke har feltet.

        :raises RelationsFejl: Hvis en relation ikke kan mappes sikkert
        """
        PAGE_SIZE = 50
        body = {
            "columns": ["name", "type", "responsibilityTypeCode", "startDate", "endDate"],
            "paging": {"pageNumber": 0, "pageSize": PAGE_SIZE},
            "sort": [
                {"fieldName": "sortableEndDate", "ascending": False},
                {"fieldName": "startDate", "ascending": False},
            ],
            "filters": [{"fieldName": "endDate", "values": [None, None, "true"]}],
            "searchFieldsDetails": [],
            "impersonateCaseworkerId": None,
            "term": "",
        }
        endpoint = f"/citizens/{borger['id']}/searchContacts"

        rå_poster: dict[str, dict] = {}
        # searchContacts tæller sider fra 0 (afprøvet december 2026)
        for side in range(max_sider):
            body["paging"] = {"pageNumber": side, "pageSize": PAGE_SIZE}
            svar = self._client.post(endpoint, json=body).json()
            data = svar.get("data") or []
            for post in data:
                rå_poster.setdefault(str(post.get("id")), post)
            if not svar.get("hasMore") or not data:
                break
        else:
            raise RelationsFejl(
                f"searchContacts: loftet på {max_sider} sider à {PAGE_SIZE} relationer blev nået."
            )

        relationer: list[dict] = []
        for post in rå_poster.values():
            try:
                type_float = float(post.get("type"))
            except (TypeError, ValueError):
                type_float = None
            if type_float not in (0.0, 1.0, 2.0):
                raise RelationsFejl(f"Ukendt type {post.get('type')!r} på relation {post.get('id')}")
            relation_type = int(type_float)

            actor_id = post.get("actorId")
            if not actor_id:
                raise RelationsFejl(f"Relation {post.get('id')} mangler actorId")

            kode = post.get("responsibilityTypeCode")
            supplerende = post.get("supplementalCaseId")
            if relation_type in (0, 2) and not kode:
                raise RelationsFejl(f"Relation {post.get('id')} (type {relation_type}) mangler ansvarskode")

            relationer.append({
                "id": str(post.get("id")),
                "actorId": str(actor_id).lower(),
                "type": relation_type,
                "responsibilityTypeCode": kode if relation_type != 1 else None,
                "responsibilityTypeName": (post.get("responsibilityTypeName") or "").strip(),
                "supplementalCaseId": str(supplerende) if supplerende is not None else None,
                "showInJobnet": None,
            })

        skal_have_jobnet = [r for r in relationer if r["type"] == 0 and r["supplementalCaseId"] is None]
        if skal_have_jobnet:
            historik = self._client.get(f"/responsibleCaseworkers/all/byCitizen/{borger['id']}").json() or []
            aktive = [h for h in historik if h.get("endDate") is None]
            for relation in skal_have_jobnet:
                værdier = {
                    h.get("showInJobnet")
                    for h in aktive
                    if str(h.get("caseworkerId")).lower() == relation["actorId"]
                    and (h.get("responsibilityName") or "").strip() == relation["responsibilityTypeName"]
                }
                if len(værdier) != 1:
                    raise RelationsFejl(
                        f"Kunne ikke afgøre showInJobnet for relation {relation['id']} "
                        f"(actor {relation['actorId']}, ansvar {relation['responsibilityTypeName']!r}): "
                        f"{len(værdier)} forskellige værdier fundet"
                    )
                relation["showInJobnet"] = værdier.pop()

        return relationer

    @staticmethod
    def _byg_responsibleactors_body(relationer: list[dict]) -> dict:
        """
        Byg PUT-body'en til /citizens/{id}/responsibleactors ud fra normaliserede relationer.
        Ansvarlige på supplerende sager udelades, da body'en ikke har felt til dem.
        Grupperes pr. actor: én caseworkers-post pr. (actorId, rolle) og én privateContactPersons-post
        pr. actorId.
        En actor, der både er primær og har andet ansvar, skrives som to caseworkers-poster (role 1 og
        role 0), som Momentum selv viser det (afprøvet i edu, december 2026).
        """
        sagsbehandlere: dict[tuple, dict] = {}
        kontaktpersoner: dict[str, dict] = {}
        for r in relationer:
            if r["supplementalCaseId"] is not None:
                continue
            if r["type"] == 2:
                post = kontaktpersoner.setdefault(r["actorId"], {"actorId": r["actorId"], "responsibilityCodes": []})
                if r["responsibilityTypeCode"] not in post["responsibilityCodes"]:
                    post["responsibilityCodes"].append(r["responsibilityTypeCode"])
            elif r["type"] == 1:
                sagsbehandlere.setdefault((r["actorId"], 1), {"actorId": r["actorId"], "role": 1, "responsibilities": []})
            else:
                post = sagsbehandlere.setdefault((r["actorId"], 0), {"actorId": r["actorId"], "role": 0, "responsibilities": []})
                post["responsibilities"].append({
                    "responsibilityCode": r["responsibilityTypeCode"],
                    "showInJobnet": r["showInJobnet"],
                })
        return {
            "caseworkers": list(sagsbehandlere.values()),
            "privateContactPersons": list(kontaktpersoner.values()),
        }

    def _hent_responsibleactors_body(self, borger: dict) -> dict:
        """
        Borgerens nuværende aktive ansvarlige som en PUT-body:
        {"caseworkers": [{"actorId", "role", "responsibilities"}], "privateContactPersons": [{"actorId", "responsibilityCodes"}]}

        :raises RelationsFejl: Hvis en relation ikke kan mappes sikkert
        """
        return self._byg_responsibleactors_body(self._hent_relationer(borger))

    @staticmethod
    def _find_primaer(relationer: list[dict]) -> Optional[str]:
        primaere = {r["actorId"] for r in relationer if r["type"] == 1 and r["supplementalCaseId"] is None}
        if len(primaere) > 1:
            raise RelationsFejl(f"Borgeren har flere primære sagsbehandlere: {sorted(primaere)}")
        return primaere.pop() if primaere else None

    @staticmethod
    def _relationsnøgle(r: dict) -> tuple:
        return (r["actorId"], r["type"], r["responsibilityTypeCode"], r["supplementalCaseId"], r["showInJobnet"])

    def _put_og_kontroller(self, borger: dict, før: list[dict], forventet: list[dict]) -> bool:
        from collections import Counter

        body = self._byg_responsibleactors_body(forventet)
        endpoint = f"/citizens/{borger['id']}/responsibleactors"
        response = self._client.put(endpoint, json=body)
        if response.status_code != 200:
            raise RelationsFejl(f"PUT {endpoint} returnerede status {response.status_code}")

        efter = self._hent_relationer(borger)
        if Counter(map(self._relationsnøgle, efter)) != Counter(map(self._relationsnøgle, forventet)):
            raise RelationsFejl(
                "Kontrollen efter PUT viser andre ændringer af borgerens relationer end forventet. "
                "Ret manuelt.\n"
                f"Før: {før}\nForventet: {forventet}\nEfter: {efter}"
            )
        return True

    def fjern_primaer_sagsbehandler(self, borger: dict, actor_id: Optional[str] = None) -> bool:
        """
        Fjern borgerens primære sagsbehandler (role 1), så borgeren står uden primær.
        Alle andre relationer (øvrige sagsbehandlere, private kontaktpersoner, ansvarlige på
        supplerende sager) bevares uændret. Er primæren også ansvarlig på anden vis, bevares den post.

        Afprøvet i edu (december 2026): ansvarlige på supplerende sager, private kontaktpersoner med
        flere ansvar og showInJobnet bevares, og startDate på uberørte relationer nulstilles ikke.

        :param borger: Borgerens data som en Dict (fra hent_borger)
        :param actor_id: Hvis angivet, fjernes primæren kun, hvis det er denne actor
        :return: True hvis primæren blev fjernet og kontrollen bestod. False hvis intet er ændret,
            fordi borgeren ingen primær har, eller primæren ikke er actor_id.
        :raises RelationsFejl: Hvis en relation ikke kan mappes, eller kontrollen efter PUT fejler
        :raises httpx.HTTPStatusError: Hvis et HTTP-kald fejler
        """
        før = self._hent_relationer(borger)
        primaer = self._find_primaer(før)
        if primaer is None:
            return False
        if actor_id is not None and str(actor_id).lower() != primaer:
            return False

        forventet = [r for r in før if not (r["type"] == 1 and r["supplementalCaseId"] is None)]
        return self._put_og_kontroller(borger, før, forventet)

    def skift_primaer_sagsbehandler(
        self,
        borger: dict,
        ny_primaer_actor_id: str,
        nuvaerende_actor_id: Optional[str] = None,
    ) -> bool:
        """
        Sæt en ny primær sagsbehandler i stedet for den nuværende.
        Alle andre relationer bevares uændret, bortset fra at et eventuelt andet ansvar, som den nye
        primære allerede har på borgeren (fx sekundær), erstattes af den primære post.
        Borgerens team ændres ikke.

        Afprøvet i edu (december 2026): ansvarlige på supplerende sager, private kontaktpersoner med
        flere ansvar og showInJobnet bevares, og startDate på uberørte relationer nulstilles ikke.

        :param borger: Borgerens data som en Dict (fra hent_borger)
        :param ny_primaer_actor_id: Actor-id på den nye primære sagsbehandler
        :param nuvaerende_actor_id: Hvis angivet, skiftes kun, hvis det er borgerens nuværende primære
        :return: True hvis skiftet lykkedes og kontrollen bestod. False hvis intet er ændret, fordi
            borgeren ingen primær har, primæren ikke er nuvaerende_actor_id, eller den nye allerede er primær.
        :raises RelationsFejl: Hvis en relation ikke kan mappes, eller kontrollen efter PUT fejler
        :raises httpx.HTTPStatusError: Hvis et HTTP-kald fejler
        """
        ny = str(ny_primaer_actor_id).lower()
        før = self._hent_relationer(borger)
        primaer = self._find_primaer(før)
        if primaer is None:
            return False
        if nuvaerende_actor_id is not None and str(nuvaerende_actor_id).lower() != primaer:
            return False
        if ny == primaer:
            return False

        forventet = [
            r for r in før
            if r["supplementalCaseId"] is not None
            or not (r["type"] == 1 or (r["type"] == 0 and r["actorId"] == ny))
        ]
        forventet.append({
            "id": None,
            "actorId": ny,
            "type": 1,
            "responsibilityTypeCode": None,
            "responsibilityTypeName": "",
            "supplementalCaseId": None,
            "showInJobnet": None,
        })
        return self._put_og_kontroller(borger, før, forventet)
