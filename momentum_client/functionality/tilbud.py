from typing import Optional
from momentum_client.client import MomentumClient


class TilbudClient:
    def __init__(self, client: MomentumClient):
        self._client = client

    def hent_tilbud(self, id: str, type: str = "education") -> Optional[dict]:
        """
        Hent et specifikt tilbud baseret på ID.

        :param id: ID for det ønskede tilbud (offerId, fx fra en placering)
        :param type: Type af tilbud, fx "education" (standard) eller "assistance"
        :return: Tilbud som dict eller None hvis ikke fundet
        """
        endpoint = f"/offers/{type}/{id}"
        response = self._client.get(endpoint)
        if response.status_code == 404:
            return None
        return response.json()

    def søg_kurser(self, søgeterm: str, kun_aktive: bool = True, antal: int = 200) -> list[dict]:
        """
        Søg efter kurser via /coursesearch (som Blue Prisms "Søg i kurser").

        :param søgeterm: Hvad der søges efter
        :param kun_aktive: Om kun aktive kurser skal returneres
        :param antal: Maks. antal resultater (én side)
        :return: Liste af kurser (feltet `data` i svaret), tom liste hvis ingen
        """
        body = {
            "term": søgeterm,
            "size": antal,
            "skip": 0,
            "allowedCategories": ["Company"],
            "isActive": kun_aktive,
        }
        response = self._client.post("/coursesearch", json=body)
        return response.json().get("data") or []
