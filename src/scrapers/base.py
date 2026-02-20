from typing import List, Dict


class BaseScraper:
    name = "base"

    def search(self, query: str) -> List[Dict]:
        raise NotImplementedError()
