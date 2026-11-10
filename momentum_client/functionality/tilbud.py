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
