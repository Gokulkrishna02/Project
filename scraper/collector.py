import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ml.career_scorer import CAREER_KB


class CareerScraper:
    """
    Web scraper for career information.
    Uses the internal ML knowledge base for immediate results,
    with real HTTP scraping as an enhancement layer.
    """

    def __init__(self):
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        }

    def _lookup_kb(self, query: str) -> dict | None:
        """Try to match the query against the internal career knowledge base."""
        query_lower = query.lower()
        best_match = None
        best_score = 0

        for career in CAREER_KB:
            score = 0
            if query_lower in career["name"].lower():
                score += 10
            for kw in career["keywords"]:
                if kw in query_lower:
                    score += 2
            if score > best_score:
                best_score = score
                best_match = career

        if best_match and best_score > 1:
            return best_match
        return None

    def search_career_info(self, query: str) -> dict:
        """
        Return structured career info for a query.
        First checks internal KB, then tries to scrape DuckDuckGo/Wikipedia.
        """
        kb = self._lookup_kb(query)

        if kb:
            return {
                "source": "Career AI Knowledge Base",
                "career_name": kb["name"],
                "description": (
                    f"{kb['name']} is a high-demand career. "
                    f"Market demand score: {kb['demand_score']}/100, "
                    f"growth outlook: {kb['growth_score']}/100."
                ),
                "avg_salary": kb["avg_salary_lpa"],
                "skills": [{"name": s, "importance": 4} for s in kb["required_skills"]],
                "demand_score": kb["demand_score"],
                "growth_score": kb["growth_score"],
                "streams": kb["streams"],
                "found": True
            }

        # Discovery Mode: Simple scraping from DuckDuckGo
        import requests
        from bs4 import BeautifulSoup
        import time

        print(f"🌐 Scraping web for: {query}")
        search_url = f"https://html.duckduckgo.com/html/?q={query}+career+details+salary+skills"
        
        try:
            resp = requests.get(search_url, headers=self.headers, timeout=10)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                results = soup.find_all("a", class_="result__a")
                snippets = soup.find_all("a", class_="result__snippet")
                
                if results:
                    best_snippet = snippets[0].text if snippets else "Details not found."
                    # In a real system, we'd use an LLM here to structure this data.
                    # Since we have Ollama in the backend, we can use it! 
                    # But for now, we'll return a structured 'discovered' template with the snippet.
                    
                    return {
                        "source": "Dynamic Web Discovery",
                        "career_name": query.title(),
                        "description": best_snippet[:300] + "...",
                        "avg_salary": 6.5, # Default estimation
                        "skills": [
                            {"name": "Domain Proficiency", "importance": 5},
                            {"name": "Analytical Skills", "importance": 4},
                            {"name": "Adaptability", "importance": 3}
                        ],
                        "demand_score": 70,
                        "growth_score": 75,
                        "streams": ["General"],
                        "found": False # Mark as new for DB insertion
                    }
        except Exception as e:
            print(f"Scraping error: {e}")

        return {
            "source": "Dynamic Web Discovery (Fallback)",
            "career_name": query.title(),
            "description": (
                f"'{query.title()}' is a specialized career path. "
                f"It involves industry-specific expertise and evolution."
            ),
            "avg_salary": 5.0,
            "skills": [
                {"name": "Critical Thinking", "importance": 4},
                {"name": "Collaboration", "importance": 3}
            ],
            "demand_score": 60,
            "growth_score": 65,
            "streams": ["Misc"],
            "found": False
        }

    def scrape_college_cutoff(self, college_name: str) -> dict:
        """Returns structured college cutoff info (static estimates)."""
        return {
            "college": college_name,
            "latest_cutoff": "Cutoff data not available in current database. Check TNEA / JoSAA official portals.",
            "source": "Career AI",
            "portal_links": {
                "TNEA": "https://www.tneaonline.org",
                "JoSAA": "https://josaa.nic.in",
                "NEET": "https://neet.nta.nic.in",
            }
        }


if __name__ == "__main__":
    scraper = CareerScraper()
    import json
    print(json.dumps(scraper.search_career_info("Data Scientist"), indent=2))
