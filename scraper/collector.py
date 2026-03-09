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
        import ollama

        print(f"🌐 Scraping web for: {query}")
        search_url = f"https://html.duckduckgo.com/html/?q={query}+career+details+salary+skills+india"
        
        try:
            resp = requests.get(search_url, headers=self.headers, timeout=10)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                snippets = [s.text for s in soup.find_all("a", class_="result__snippet")]
                
                if snippets:
                    context = "\n".join(snippets[:5])
                    
                    # Use Ollama to structure the findings
                    prompt = f"""
                    Based on these search results for the career '{query}', extract:
                    1. Proper Job Title
                    2. A 2-3 sentence description
                    3. Average entry-level salary in LPA (Lakhs Per Annum) in India (just the number)
                    4. Top 5 essential skills (comma separated)

                    Search Results:
                    {context}

                    Return ONLY a JSON object with keys: "title", "description", "avg_salary", "skills".
                    """
                    
                    try:
                        ai_response = ollama.chat(
                            model="llama3.2:1b",
                            messages=[{"role": "user", "content": prompt}],
                            format="json"
                        )
                        import json
                        structured = json.loads(ai_response["message"]["content"])
                        
                        return {
                            "source": "AI-Enhanced Web Discovery",
                            "career_name": structured.get("title", query.title()),
                            "title": structured.get("title", query.title()),
                            "description": structured.get("description", "Details found online."),
                            "avg_salary": structured.get("avg_salary", 5.0),
                            "skills_required": [s.strip() for s in str(structured.get("skills", "")).split(",") if s.strip()],
                            "skills": [{"name": s.strip(), "importance": 4} for s in str(structured.get("skills", "")).split(",") if s.strip()],
                            "demand_score": 75,
                            "growth_score": 75,
                            "found": False
                        }
                    except Exception as ai_err:
                        print(f"AI structuring error: {ai_err}")
        except Exception as e:
            print(f"Scraping error: {e}")

        return {
            "source": "Dynamic Web Discovery (Fallback)",
            "career_name": query.title(),
            "title": query.title(),
            "description": f"'{query.title()}' involves specialized industry knowledge and practical expertise.",
            "avg_salary": 5.0,
            "skills_required": ["Communication", "Problem Solving", "Domain Knowledge"],
            "skills": [
                {"name": "Communication", "importance": 4},
                {"name": "Problem Solving", "importance": 4}
            ],
            "demand_score": 60,
            "growth_score": 65,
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
