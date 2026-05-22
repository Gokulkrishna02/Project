import re
import io
try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    from docx import Document
except ImportError:
    Document = None

class ResumeParser:
    def __init__(self):
        # Common skills to look for
        self.SKILLS_DB = [
            "Python", "Java", "C++", "C#", "JavaScript", "HTML", "CSS", "React", "Node.js",
            "SQL", "NoSQL", "MongoDB", "PostgreSQL", "AWS", "Azure", "Docker", "Kubernetes",
            "Machine Learning", "Deep Learning", "Data Analysis", "Statistics", "Calculus",
            "Communication", "Leadership", "Project Management", "Agile", "Scrum",
            "TensorFlow", "PyTorch", "NLP", "Computer Vision", "PowerBI", "Tableau",
            "Figma", "UI/UX", "Graphic Design", "AutoCAD", "MATLAB", "Linux", "Git"
        ]

    def extract_text_from_pdf(self, file_bytes):
        reader = PdfReader(io.BytesIO(file_bytes))
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        return text

    def extract_text_from_docx(self, file_bytes):
        doc = Document(io.BytesIO(file_bytes))
        text = "\n".join([para.text for para in doc.paragraphs])
        return text

    def analyze(self, text):
        found_skills = []
        for skill in self.SKILLS_DB:
            if re.search(r'\b' + re.escape(skill) + r'\b', text, re.IGNORECASE):
                found_skills.append(skill)
        
        email = re.search(r'[\w\.-]+@[\w\.-]+', text)
        phone = re.search(r'\+?\d{10,12}', text)
        has_links = bool(re.search(r'github\.com|linkedin\.com|portfolio|bitbucket', text, re.IGNORECASE))
        
        # Section Detection
        has_projects = bool(re.search(r'projects|portfolio', text, re.IGNORECASE))
        has_experience = bool(re.search(r'experience|work history|employment', text, re.IGNORECASE))
        has_education = bool(re.search(r'education|academic', text, re.IGNORECASE))
        has_summary = bool(re.search(r'summary|profile|about me|objective', text, re.IGNORECASE))
        
        # Professionalism checks
        action_verbs = ["built", "developed", "led", "managed", "implemented", "optimized", "created"]
        used_verbs = [v for v in action_verbs if v in text.lower()]
        
        suggestions = []
        if not has_summary:
            suggestions.append("Add a 'Professional Summary' to the top. It should be 2-3 lines summarizing your value proposition.")
        if not has_projects:
            suggestions.append("Critical: Add a 'Projects' section. Practical work is more important than theoretical knowledge in the current market.")
        if not has_links:
            suggestions.append("Include links to your GitHub, LinkedIn, or personal portfolio. Recruiters want to see your actual work.")
        if len(used_verbs) < 3:
            suggestions.append("Use stronger action verbs (e.g., 'Optimized' instead of 'Worked on') to describe your achievements.")
            
        # Context-aware project suggestions
        project_ideas = []
        if "Python" in found_skills or "JavaScript" in found_skills:
            project_ideas.append("Build a 'Career Path Recommender' app using your current tech stack.")
        if "Machine Learning" in found_skills:
            project_ideas.append("Create a 'Mental Health Sentiment Analysis' tool using social media data.")
        if "React" in found_skills:
            project_ideas.append("Develop a 'Real-time Portfolio Dashboard' showing live job stats.")

        # Best places to update (UI improvement suggestion)
        update_platforms = {
            "Projects": "GitHub / Vercel",
            "Certifications": "LinkedIn / Coursera",
            "Technical Skills": "Portfolio Site / Blog",
            "Profile Summary": "Resume Header / LinkedIn About"
        }

        # Calculate score out of 10
        raw_score = 1 + len(found_skills)*0.5 + (1.5 if has_projects else 0) + (1.5 if has_links else 0) + (1.0 if has_summary else 0)
        final_score = min(10.0, round(raw_score, 1))

        return {
            "skills": found_skills,
            "email": email.group(0) if email else None,
            "phone": phone.group(0) if phone else None,
            "suggestions": suggestions,
            "update_platforms": update_platforms,
            "project_ideas": project_ideas,
            "score": final_score
        }

if __name__ == "__main__":
    parser = ResumeParser()
    test_text = "I am a Python developer with experience in SQL and AWS. I have worked on projects like ChatBot."
    print(parser.analyze(test_text))
