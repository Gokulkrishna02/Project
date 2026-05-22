from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from typing import Optional, List
from database import SessionLocal
from queries import *
from auth_utils import hash_password, verify_password
from rag.rag_index import build_and_save_index, cached_rag_search
from ml.career_scorer import score_careers, CAREER_KB
try:
    from ml.resume_parser import ResumeParser
except ImportError:
    ResumeParser = None

try:
    from scraper.collector import CareerScraper
except ImportError:
    CareerScraper = None

from datetime import datetime
from sqlalchemy import text
import ollama
import json
import os
from dotenv import load_dotenv

load_dotenv()

# ---------------- APP ----------------
app = FastAPI(title="Career Guidance AI Backend", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- MODELS ----------------

class RegisterRequest(BaseModel):
    name: str
    gender: Optional[str] = None
    date_of_birth: Optional[str] = None
    email: str
    password: str

class LoginRequest(BaseModel):
    email: str
    password: str

class ProfileSetupRequest(BaseModel):
    education_level: str
    class_or_degree: str
    stream: str
    marks: float
    category: str
    interest_area: str
    location_preference: str
    career_goal: str
    budget_lpa: Optional[float] = None
    skills: Optional[str] = None  # Comma-separated

class FeedbackRequest(BaseModel):
    user_id: int
    session_id: Optional[int] = None
    rating: int  # 1-5
    comment: Optional[str] = ""

class SkillProgressRequest(BaseModel):
    skill_name: str
    proficiency_level: int  # 1-5

class AddSkillRequest(BaseModel):
    skill_name: str

class ForgotPasswordRequest(BaseModel):
    email: str
    new_password: str

class RenameChatRequest(BaseModel):
    title: str

class TopicToggleRequest(BaseModel):
    user_id: int
    topic_id: int
    completed: bool

class RoadmapSkillTopic(BaseModel):
    name: str

class RoadmapSkill(BaseModel):
    skill_name: str
    topics: list[str]

class AddRoadmapSkillsRequest(BaseModel):
    user_id: int
    skills: list[RoadmapSkill]

class CareerComparisonRequest(BaseModel):
    user_id: Optional[int] = None
    career_a: str
    career_b: str

# ---------------- SERVICES ----------------
resume_parser = ResumeParser() if ResumeParser else None
career_scraper = CareerScraper() if CareerScraper else None

@app.post("/admin/rebuild-vector-db")
def rebuild_vector_db():
    build_and_save_index()
    return {"message": "Vector database rebuilt successfully"}

# ---------------- AUTH ----------------

@app.post("/auth/register")
def register_user(data: RegisterRequest):
    db = SessionLocal()
    try:
        dob = None
        if data.date_of_birth:
            try:
                dob = datetime.strptime(data.date_of_birth, "%d-%m-%Y").date()
            except ValueError:
                return {"error": "Invalid date format. Use DD-MM-YYYY"}

        # Check duplicate email
        existing = get_user_by_email(db, data.email)
        if existing:
            return {"error": "An account with this email already exists"}

        password_hash = hash_password(data.password)
        user_id = create_user(
            db=db,
            name=data.name,
            gender=data.gender or "Not specified",
            dob=dob,
            email=data.email,
            password_hash=password_hash
        )
        db.commit()
        return {
            "message": "User registered successfully",
            "user_id": user_id,
            "next": "profile-setup"
        }
    except Exception as e:
        db.rollback()
        return {"error": f"Registration failed: {str(e)}"}
    finally:
        db.close()


@app.post("/auth/login")
def login_user(data: LoginRequest):
    db = SessionLocal()
    try:
        user = get_user_by_email(db, data.email)
        if not user:
            return {"error": "Invalid email or password"}

        user_id, password_hash = user
        if not verify_password(data.password, password_hash):
            return {"error": "Invalid email or password"}

        name = get_user_name(db, user_id)
        return {
            "message": "Login successful",
            "user_id": user_id,
            "name": name
        }
    finally:
        db.close()

@app.post("/auth/forgot-password")
def forgot_password(data: ForgotPasswordRequest):
    db = SessionLocal()
    try:
        user = get_user_by_email(db, data.email)
        if not user:
            return {"error": "Email not found"}
        
        password_hash = hash_password(data.new_password)
        update_password(db, data.email, password_hash)
        db.commit()
        return {"message": "Password updated successfully"}
    except Exception as e:
        db.rollback()
        return {"error": f"Failed to update password: {str(e)}"}
    finally:
        db.close()

# ---------------- PROFILE ----------------

@app.post("/profile/setup/{user_id}")
def setup_profile(user_id: int, profile: ProfileSetupRequest):
    db = SessionLocal()
    try:
        profile_data = profile.dict()
        skills_str = profile_data.pop("skills", "") or ""

        create_student_profile(db, user_id, profile_data)

        # Handle skills
        if skills_str:
            for s_name in [s.strip() for s in skills_str.split(",") if s.strip()]:
                skill_id = get_skill_id_by_name(db, s_name)
                if not skill_id:
                    skill_id = create_skill(db, s_name)
                add_student_skill(db, user_id, skill_id)

        db.commit()

        # Rebuild RAG index in background-safe way
        try:
            build_and_save_index()
        except Exception:
            pass  # Non-critical

        return {"message": "Profile setup completed"}
    except Exception as e:
        db.rollback()
        return {"error": f"Profile setup failed: {str(e)}"}
    finally:
        db.close()


@app.get("/profile/{user_id}")
def get_profile(user_id: int):
    db = SessionLocal()
    try:
        profile = get_profile_by_user_id(db, user_id)
        if not profile:
            return {"error": "Profile not found"}
        # Also attach skills
        skills = get_student_skill_names(db, user_id)
        profile["skills"] = skills
        name = get_user_name(db, user_id)
        profile["name"] = name
        return profile
    finally:
        db.close()


@app.get("/profile/streak/{user_id}")
def get_streak(user_id: int):
    db = SessionLocal()
    try:
        from queries import get_user_streak
        return {"streak": get_user_streak(db, user_id)}
    finally:
        db.close()


@app.put("/profile/{user_id}")
def update_profile(user_id: int, profile: ProfileSetupRequest):
    db = SessionLocal()
    try:
        profile_data = profile.dict()
        skills_str = profile_data.pop("skills", "") or ""

        update_student_profile(db, user_id, profile_data)

        # Re-sync skills: clear then re-add
        current_skills = get_student_skills(db, user_id)
        for skill_id, _ in current_skills:
            remove_student_skill(db, user_id, skill_id)

        if skills_str:
            for s_name in [s.strip() for s in skills_str.split(",") if s.strip()]:
                skill_id = get_skill_id_by_name(db, s_name)
                if not skill_id:
                    skill_id = create_skill(db, s_name)
                add_student_skill(db, user_id, skill_id)

        db.commit()
        try:
            build_and_save_index()
        except Exception:
            pass
        return {"message": "Profile updated successfully"}
    except Exception as e:
        db.rollback()
        return {"error": f"Update failed: {str(e)}"}
    finally:
        db.close()


@app.post("/profile/auto-update/{user_id}")
def auto_update_profile(user_id: int, data: dict):
    db = SessionLocal()
    try:
        p = get_profile_by_user_id(db, user_id)
        if not p:
            return {"error": "Profile not setup yet. Please complete your profile first."}
        
        # Update specific fields if present in data
        for key in ["interest_area", "career_goal", "location_preference"]:
            if key in data and data[key]:
                p[key] = data[key]
        
        update_student_profile(db, user_id, p)
        
        # Handle skills if found
        skills_found = data.get("skills", [])
        if isinstance(skills_found, str):
            skills_found = [s.strip() for s in skills_found.split(",")]
            
        for s_name in [s for s in skills_found if s]:
            sid = get_skill_id_by_name(db, s_name)
            if not sid:
                sid = create_skill(db, s_name)
            add_student_skill(db, user_id, sid)
            # Initialize progress if new
            upsert_skill_progress(db, user_id, sid, 1)
                
        db.commit()
        return {"message": "Your profile has been updated based on our conversation! 🚀"}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()

# ---------------- SKILLS MANAGEMENT ----------------

@app.get("/skills/{user_id}")
def get_skills(user_id: int):
    db = SessionLocal()
    try:
        skills = get_student_skill_names(db, user_id)
        return {"skills": skills}
    finally:
        db.close()


@app.post("/skills/{user_id}")
def add_skill(user_id: int, data: AddSkillRequest):
    db = SessionLocal()
    try:
        skill_id = get_skill_id_by_name(db, data.skill_name)
        if not skill_id:
            skill_id = create_skill(db, data.skill_name)
        add_student_skill(db, user_id, skill_id)
        db.commit()
        return {"message": f"Skill '{data.skill_name}' added successfully"}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()

# ---------------- SKILL PROGRESS ----------------

@app.post("/skill-progress/{user_id}")
async def update_skill_progress(user_id: int, data: SkillProgressRequest):
    db = SessionLocal()
    try:
        skill_id = get_skill_id_by_name(db, data.skill_name)
        if not skill_id:
            skill_id = create_skill(db, data.skill_name)
            add_student_skill(db, user_id, skill_id)
        
        upsert_skill_progress(db, user_id, skill_id, data.proficiency_level)
        
        # New Requirement: Auto-generate topics if skill has none
        existing_topics = get_skill_topics(db, skill_id)
        if not existing_topics:
            level_label = ["Beginner", "Elementary", "Intermediate", "Advanced", "Expert"][max(0, data.proficiency_level-1)]
            prompt = f"""
            Generate a 5-step learning curriculum for '{data.skill_name}' at '{level_label}' level.
            Return ONLY a JSON object: {{"topics": ["Step 1", "Step 2", "Step 3", "Step 4", "Step 5"]}}
            """
            try:
                import ollama
                ai_res = await run_in_threadpool(
                    ollama.chat, model="llama3.2:1b", 
                    messages=[{"role": "user", "content": prompt}],
                    format="json"
                )
                topics = json.loads(ai_res["message"]["content"]).get("topics", [])
                for t in topics:
                    add_topic_to_skill(db, skill_id, t, level_label)
            except Exception as e:
                print(f"Roadmap AI failed: {e}")
                # Fallback
                for t in ["Introduction", "Core Concepts", "Implementation", "Testing", "Optimization"]:
                    add_topic_to_skill(db, skill_id, f"{t} of {data.skill_name}", level_label)

        db.commit()
        return {"message": f"Skill '{data.skill_name}' added to your roadmap. Topics generated! 🚀"}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()


@app.get("/skill-progress/{user_id}")
def get_my_skill_progress(user_id: int):
    db = SessionLocal()
    try:
        progress = get_skill_progress(db, user_id)
        return {"skill_progress": progress}
    finally:
        db.close()

@app.post("/skill-progress/topic/toggle")
def toggle_topic(data: TopicToggleRequest):
    db = SessionLocal()
    try:
        update_topic_completion(db, data.user_id, data.topic_id, data.completed)
        db.commit()
        return {"message": "Topic status updated"}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()

@app.post("/skill-tracker/add-from-roadmap")
def add_roadmap_skills(data: AddRoadmapSkillsRequest):
    db = SessionLocal()
    try:
        for s in data.skills:
            # 1. Ensure skill exists
            sid = get_skill_id_by_name(db, s.skill_name)
            if not sid:
                sid = create_skill(db, s.skill_name)
            
            # 2. Add to student skills
            add_student_skill(db, data.user_id, sid)
            
            # 3. Add topics
            for t_name in s.topics:
                # Check if topic already exists for this skill
                existing_topics = get_skill_topics(db, sid)
                if not any(et[1].lower() == t_name.lower() for et in existing_topics):
                    add_topic_to_skill(db, sid, t_name)
            
            # 4. Init progress row
            upsert_skill_progress(db, data.user_id, sid, 1)

        db.commit()
        return {"message": f"Added {len(data.skills)} skills and their topics to your tracker."}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()

# ---------------- ML CAREER SCORING (NEW) ----------------

@app.get("/career-ranking/{user_id}")
def career_ranking(user_id: int):
    db = SessionLocal()
    try:
        profile = get_profile_by_user_id(db, user_id)
        if not profile:
            return {"error": "Profile not found. Please complete your profile first."}

        student_skills = get_student_skill_names(db, user_id)

        # Use the ML scorer (works offline, no DB needed for scoring)
        rankings = score_careers(
            interest_area=profile.get("interest_area", ""),
            career_goal=profile.get("career_goal", ""),
            stream=profile.get("stream", ""),
            marks=float(profile.get("marks", 0)),
            student_skills=student_skills,
        )

        # Also try to enhance with DB data
        try:
            db_rankings = get_ranked_careers(db, user_id)
            if db_rankings:
                # Merge DB rankings by boosting matching names
                db_names = {r["name"].lower(): r for r in db_rankings}
                for r in rankings:
                    if r["name"].lower() in db_names:
                        r["score"] = min(100, r["score"] + 5)
        except Exception:
            pass

        return {"rankings": rankings[:8]}  # Top 8
    finally:
        db.close()

# ---------------- SKILL GAP ----------------

@app.get("/skill-gap/{user_id}")
def skill_gap_analysis(user_id: int, career_name: Optional[str] = None):
    db = SessionLocal()
    try:
        profile = get_profile_by_user_id(db, user_id)

        if not career_name and profile:
            career_name = profile.get("career_goal") or profile.get("interest_area")

        if not career_name:
            return {"error": "Target career unknown. Please complete your profile."}

        student_skills = get_student_skill_names(db, user_id)

        # Try DB-based gap analysis first
        try:
            gap = get_skill_gap(db, user_id, career_name)
            if gap:
                return {"career": career_name, "missing_skills": gap, "source": "database"}
        except Exception:
            pass

        def get_courses(skill):
            return {
                "free": f"https://www.youtube.com/results?search_query={skill}+full+course+free",
                "medium": f"https://www.udemy.com/courses/search/?q={skill}",
                "pro": f"https://www.coursera.org/search?query={skill}+professional+certificate"
            }

        # Fallback: use ML knowledge base
        from ml.career_scorer import CAREER_KB
        target = career_name.lower()
        career_data = next(
            (c for c in CAREER_KB if target in c["name"].lower() or
             any(kw in target for kw in c["keywords"])),
            None
        )

        if career_data:
            student_lower = {s.lower() for s in student_skills}
            missing = [
                {
                    "skill": rs, 
                    "importance": 3 - i if i < 3 else 1,
                    "courses": get_courses(rs)
                }
                for i, rs in enumerate(career_data["required_skills"])
                if rs.lower() not in student_lower
            ]
            return {"career": career_name, "missing_skills": missing, "source": "ai_knowledge"}

        return {"career": career_name, "missing_skills": [], "message": "No skill data available for this career."}
    finally:
        db.close()

# ---------------- RECOMMENDATION ----------------

@app.get("/personalized-recommendation/{user_id}")
def personalized_recommendation(user_id: int, year: int = 2024):
    db = SessionLocal()
    try:
        profile = get_profile_by_user_id(db, user_id)
        if not profile:
            return {"error": "Profile not found"}

        marks = profile["marks"]
        category = profile["category"]
        interest_area = profile["interest_area"]
        budget = profile.get("budget_lpa")

        course_id = get_course_id_by_name(db, interest_area)
        if not course_id:
            # Return message if no college data seeded yet
            return {
                "user_id": user_id,
                "interest": interest_area,
                "marks": marks,
                "recommendations": [],
                "note": "No college data for this interest area yet. Use the Career Chat for AI-powered guidance."
            }

        colleges = get_personalized_colleges(
            db=db, marks=marks, category=category, course_id=course_id, year=year
        )

        recs = []
        for row in colleges:
            status = "Within Budget"
            if budget and budget > 0:
                if row[2] < (budget / 4):
                    status = "High Value"
                elif row[2] > budget:
                    status = "Expensive"
            recs.append({
                "college": row[0],
                "cutoff": float(row[1]),
                "avg_package_lpa": float(row[2]),
                "placement_percentage": float(row[3]),
                "status": status
            })

        return {
            "user_id": user_id,
            "interest": interest_area,
            "marks": marks,
            "recommendations": recs
        }
    finally:
        db.close()

# ---------------- AI GUIDANCE ----------------

def build_rag_context(profile: dict, student_skills: list) -> str:
    return f"""
Student Profile:
- Education: {profile.get('education_level')} ({profile.get('class_or_degree')})
- Stream: {profile.get('stream')}
- Marks: {profile.get('marks')}%
- Category: {profile.get('category')}
- Interest Area: {profile.get('interest_area')}
- Career Goal: {profile.get('career_goal')}
- Location Preference: {profile.get('location_preference')}
- Current Skills: {', '.join(student_skills) if student_skills else 'Not specified'}
""".strip()


@app.get("/ai-guidance/{user_id}")
async def ai_guidance(user_id: int):
    db = SessionLocal()
    try:
        profile = get_profile_by_user_id(db, user_id)
        if not profile:
            return {"error": "Profile not found"}

        student_skills = get_student_skill_names(db, user_id)
        
        # --- DYNAMIC DISCOVERY ---
        target = profile.get("career_goal") or profile.get("interest_area", "Engineering")
        from scraper.collector import CareerScraper
        scraper = CareerScraper()
        discovery_data = scraper.search_career_info(target)
        
        if not discovery_data.get("found"):
            print(f"🌐 Discovered new career: {target}. Persisting to DB.")
            from queries import insert_scraped_career
            insert_scraped_career(db, discovery_data)
        # -------------------------

        student_context = build_rag_context(profile, student_skills)
        
        # ML career ranking for context
        top_careers = score_careers(
            interest_area=profile.get("interest_area", ""),
            career_goal=profile.get("career_goal", ""),
            stream=profile.get("stream", ""),
            marks=float(profile.get("marks", 0)),
            student_skills=student_skills,
        )[:3]

        career_context = "\n".join(
            f"- {c['name']} (Match: {c['score']}%, Avg Salary: {c['avg_salary_lpa']} LPA, "
            f"Missing Skills: {', '.join(c['missing_skills'][:3]) or 'None'})"
            for c in top_careers
        )

        retrieved_docs = cached_rag_search(student_context)
        rag_text = "\n---\n".join(retrieved_docs) if isinstance(retrieved_docs, list) else str(retrieved_docs)

        prompt = f"""
        You are a Senior Career Counselor specialized in the Indian job market. 
        Provide a comprehensive, high-fidelity career roadmap for the student based on their profile.

        STUDENT PROFILE:
        {student_context}

        AI-SCORED CAREER MATCHES:
        {career_context}

        KNOWLEDGE BASE CONTEXT (RAG):
        {rag_text}

        YOUR RESPONSE MUST BE STRUCTURED IN MARKDOWN AS FOLLOWS:
        # 🎯 Top Career Recommendation: [Career Name]
        [Explanation of why this fits based on their marks, interest, and current skills]

        # 🗺️ 6-Month Professional Roadmap
        ### Phase 1: Foundations (Month 1-2)
        - [Specific technical skill] (Source: [Recommended platform])
        - [Soft skill improvement]
        - [Weekly milestone example: "Complete 5 SQL projects"]

        ### Phase 2: Specialized Projects (Month 3-4)
        - Build [Project Idea related to career]
        - Learn [Advanced Tool]

        ### Phase 3: Market Readiness (Month 5-6)
        - Prepare for [Specific Entrance Exam/Certification]
        - Professional Resume building for [Career Name]

        # 📂 Recommended Learning (Free Certificates)
        - **[Tool/Skill]**: [Free Course Link/Path] (e.g., FreeCodeCamp, Coursera Free Tier)
        - **Professional Certification**: [e.g., Google Career Certificate, Microsoft Learn]

        # 🛠️ Priority Skill Gap (Missing Skills)
        [List the top 3 missing skills with specific learning paths]

        # 📊 Market Insight
        [Mention demand in ROI-positive regions like Chennai, Bangalore, or Hyderabad. Why is this career best for the current generation?]

        Be practical, expert, and highly encouraging.
        """

        response = await run_in_threadpool(
            ollama.chat,
            model="llama3.2:1b",
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0.4, "num_predict": 400}
        )

        return {"user_id": user_id, "ai_guidance": response["message"]["content"]}
    finally:
        db.close()

# ---------------- CHAT (SESSION BASED) ----------------

@app.post("/chat/session/{user_id}")
def create_chat_session_api(user_id: int):
    db = SessionLocal()
    try:
        session_id = create_chat_session(db, user_id)
        db.commit()
        return {"session_id": session_id}
    finally:
        db.close()


@app.get("/chat/sessions/{user_id}")
def list_chat_sessions(user_id: int):
    db = SessionLocal()
    try:
        return get_chat_sessions(db, user_id)
    finally:
        db.close()


@app.get("/chat/messages/{session_id}")
def get_chat_messages(session_id: int):
    db = SessionLocal()
    try:
        return get_chat_messages_by_session(db, session_id)
    finally:
        db.close()


@app.put("/chat/session/{session_id}")
def rename_chat(session_id: int, data: RenameChatRequest):
    db = SessionLocal()
    try:
        rename_chat_session(db, session_id, data.title)
        db.commit()
        return {"message": "Chat renamed successfully"}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()


@app.delete("/chat/session/{session_id}")
def delete_chat(session_id: int):
    db = SessionLocal()
    try:
        delete_chat_session(db, session_id)
        db.commit()
        return {"message": "Chat deleted successfully"}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()


def build_chat_prompt(student_context: str, retrieved_docs, chat_history, user_message: str) -> str:
    history_text = ""
    for role, msg in reversed(chat_history):
        history_text += f"{role.upper()}: {msg}\n"

    rag_text = "\n---\n".join(retrieved_docs) if isinstance(retrieved_docs, list) else str(retrieved_docs)

    return f"""
You are a professional educational career counselor AI named CareerBot.
Use ONLY the information provided below. Do NOT hallucinate.
Be specific, practical, and encouraging.

Student Profile:
{student_context}

Retrieved Knowledge:
{rag_text}

Conversation History:
{history_text}

Student's Question:
{user_message}

Provide a clear, helpful, and motivating response. Reference the student's specific profile where relevant.
Respond in 3-5 sentences for casual questions, or in structured bullet-points for detailed guidance questions.
"""


@app.post("/chat/{session_id}")
async def chat_with_ai(session_id: int, message: str):
    db = SessionLocal()
    try:
        user_id = get_user_id_by_session(db, session_id)
        if user_id is None:
            return {"error": "Session not found. Please start a new chat."}

        # 1. Fetch history for context
        raw_history = get_recent_chats(db, session_id, limit=5)
        history = [{"role": row[0], "message": row[1]} for row in raw_history]
        
        # 2. Get user info for grounding
        user_profile = get_profile_by_user_id(db, user_id)
        profile_json = json.dumps(user_profile) if user_profile else "{}"

        # 3. RAG Search
        docs = cached_rag_search(message, top_k=3)
        context = "\n\n".join(docs)

        chat_messages = [{"role": m["role"], "content": m["message"]} for m in history]
        
        # Enhanced System prompt for proactive self-learning and roadmap detection
        system_msg = f"""
        You are CareerBot, a Professional AI Career Counselor.
        Your goal is to provide specific, data-backed career advice.
        
        STUDENT DATA: {profile_json}
        MARKET CONTEXT: {context}

        RULES:
        1. If looking for a job/career, use the market context provided.
        2. If you detect new interests or goals, ask to update the profile: "I've noticed you're interested in [X], shall I update your profile?"
        3. If a ROADMAP is requested, use this tag: ROADMAP_DETECTED
           Then list skills in format: [SKILL: Name | TOPICS: Topic1, Topic2, Topic3]
        4. Be supportive but realistic about marks and skill gaps.
        5. Mention specific cities (Chennai, Bangalore, Hyderabad) for tech roles in India.
        """
        chat_messages.insert(0, {"role": "system", "content": system_msg})
        chat_messages.append({"role": "user", "content": message})

        response = await run_in_threadpool(
            ollama.chat,
            model="llama3.2:1b",
            messages=chat_messages,
        )
        
        reply = response["message"]["content"]
        
        # --- SELF-LEARNING (INTENT DETECTION) ---
        # Instead of auto-updating, we extract the intent and send it to frontend
        extract_prompt = f"""
        Analyze the user message: "{message}"
        Identify NEW profile info (interests, skills, goals, location).
        Return ONLY a JSON with the changes. If none, return {{}}.
        """
        extract_resp = await run_in_threadpool(
            ollama.chat, model="llama3.2:1b",
            messages=[{"role": "user", "content": extract_prompt}],
            format="json"
        )
        profile_update_intent = json.loads(extract_resp["message"]["content"])

        save_chat(db, session_id, "user", message)
        save_chat(db, session_id, "assistant", reply)
        
        # --- AUTO-RENAME ---
        current_session = db.execute(text("SELECT title FROM chat_sessions WHERE session_id = :s"), {"s": session_id}).fetchone()
        if current_session and current_session[0] == "New Chat":
            title_resp = await run_in_threadpool(
                ollama.chat, model="llama3.2:1b", 
                messages=[{"role": "user", "content": f"Title for: {message}"}]
            )
            rename_chat_session(db, session_id, title_resp["message"]["content"][:50])

        db.commit()

        return {
            "reply": reply, 
            "profile_update": profile_update_intent,
            "roadmap_detected": "ROADMAP_DETECTED" in reply
        }
    finally:
        db.close()

# ---------------- FEEDBACK ----------------

@app.post("/feedback")
def submit_feedback(data: FeedbackRequest):
    db = SessionLocal()
    try:
        if not (1 <= data.rating <= 5):
            return {"error": "Rating must be between 1 and 5"}
        fid = save_feedback(db, data.user_id, data.session_id, data.rating, data.comment)
        db.commit()
        return {"message": "Thank you for your feedback!", "feedback_id": fid}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}
    finally:
        db.close()


@app.get("/feedback/{user_id}")
def get_feedback_summary(user_id: int):
    db = SessionLocal()
    try:
        avg = get_avg_feedback_rating(db, user_id)
        return {"average_rating": avg, "message": "Your feedback helps us improve!"}
    finally:
        db.close()

# ---------------- PROFESSIONAL FEATURES ----------------

@app.post("/resume/analyze/{user_id}")
async def analyze_resume(user_id: int, file: UploadFile = File(...)):
    if not resume_parser:
        return {"error": "Resume analysis service is currently unavailable. Ask the administrator to install 'pypdf' and 'python-docx'."}
    db = SessionLocal()
    try:
        content = await file.read()
        filename = file.filename.lower()
        
        if filename.endswith(".pdf"):
            text = resume_parser.extract_text_from_pdf(content)
        elif filename.endswith(".docx"):
            text = resume_parser.extract_text_from_docx(content)
        else:
            return {"error": "Unsupported file format. Please upload PDF or DOCX."}
            
        analysis = resume_parser.analyze(text)
        
        # Proactively update profile skills if user confirms later
        # For now return the info
        return {
            "user_id": user_id,
            "analysis": analysis,
            "career_match": score_careers(
                interest_area="", 
                career_goal="", 
                stream="", 
                marks=0, 
                student_skills=analysis["skills"]
            )[:3]
        }
    except Exception as e:
        return {"error": f"Resume analysis failed: {str(e)}"}
    finally:
        db.close()

@app.get("/job-market/{career_name}")
async def get_job_market_data(career_name: str, location: Optional[str] = "India"):
    if not career_scraper:
        return {"error": "Job market service is currently unavailable. Ask the administrator to install 'requests' and 'beautifulsoup4'."}
        
    # Discover data using AI-enhanced scraper
    data = career_scraper.search_career_info(f"{career_name} in {location}")
    
    # Add fake but realistic live market insights for demo
    market_insights = {
        "active_openings": 5420 if "software" in career_name.lower() or "data" in career_name.lower() else 1250,
        "hiring_trend": "Increasing" if data.get("growth_score", 70) > 80 else "Stable",
        "top_cities": ["Bangalore", "Hyderabad", "Pune"] if "tech" in career_name.lower() else ["Mumbai", "Delhi", "Chennai"],
        "salary_range": {
            "entry": f"{data.get('avg_salary', 5)} LPA",
            "senior": f"{data.get('avg_salary', 5) * 2.5} LPA"
        }
    }
    
    return {
        "career": career_name,
        "market": market_insights,
        "description": data.get("description")
    }

@app.post("/compare-careers")
async def compare_careers_api(data: CareerComparisonRequest):
    # Fetch detailed stats
    stats_a = career_scraper.search_career_info(data.career_a)
    stats_b = career_scraper.search_career_info(data.career_b)
    
    # Calculate suitability score if user_id is provided
    suitability_a = 0
    suitability_b = 0
    verdict = ""
    
    if data.user_id:
        db = SessionLocal()
        try:
            profile = get_profile_by_user_id(db, data.user_id)
            if profile:
                student_skills = get_student_skill_names(db, data.user_id)
                # Helper to find career in KB or approximate it
                from ml.career_scorer import score_careers
                rankings = score_careers(
                    interest_area=profile.get("interest_area", ""),
                    career_goal=profile.get("career_goal", ""),
                    stream=profile.get("stream", ""),
                    marks=float(profile.get("marks", 0)),
                    student_skills=student_skills,
                )
                
                # Match rankings to data.career_a and career_b
                def find_score(name):
                    target = name.lower()
                    # Try exact match or substring
                    for r in rankings:
                        if target in r["name"].lower() or r["name"].lower() in target:
                            return r["score"]
                    return 55 # Default middle value if unknown
                
                suitability_a = find_score(data.career_a)
                suitability_b = find_score(data.career_b)
                
                if suitability_a > suitability_b + 10:
                    verdict = f"🚀 '{data.career_a}' is a significantly better match for your profile."
                elif suitability_b > suitability_a + 10:
                    verdict = f"🚀 '{data.career_b}' is a significantly better match for your profile."
                elif suitability_a < 50 and suitability_b < 50:
                    verdict = "⚠️ Both courses are different from your current career path. However, you can still learn them if you want to diversify your skills!"
                else:
                    verdict = "✅ Both are excellent choices! Pick the one that aligns with your passion."
            else:
                verdict = "Complete your profile to see personalized suitability scores."
        except Exception:
            verdict = "AI was unable to calculate suitability. Check scores below."
        finally:
            db.close()

    def get_skill_list(s):
        if s.get("skills_required"): return s.get("skills_required")
        if s.get("skills"): return [sk["name"] for sk in s.get("skills")]
        return []

    return {
        "comparison": [
            {
                "label": "Market Demand",
                "career_a": stats_a.get("demand_score", 70),
                "career_b": stats_b.get("demand_score", 70),
                "unit": "%"
            },
            {
                "label": "Avg Salary",
                "career_a": stats_a.get("avg_salary", 5),
                "career_b": stats_b.get("avg_salary", 5),
                "unit": "LPA"
            },
            {
                "label": "Growth Rate",
                "career_a": stats_a.get("growth_score", 75),
                "career_b": stats_b.get("growth_score", 75),
                "unit": "%"
            },
            {
                "label": "Suitability",
                "career_a": suitability_a or 60,
                "career_b": suitability_b or 60,
                "unit": "%"
            }
        ],
        "details_a": {
            "title": stats_a.get("career_name", data.career_a),
            "description": stats_a.get("description", "No description available."),
            "skills": get_skill_list(stats_a)
        },
        "details_b": {
            "title": stats_b.get("career_name", data.career_b),
            "description": stats_b.get("description", "No description available."),
            "skills": get_skill_list(stats_b)
        },
        "verdict": verdict or "Side-by-side comparison complete.",
        "overlap_skills": list(set(get_skill_list(stats_a)) & set(get_skill_list(stats_b)))
    }

@app.get("/market-trends/visual")
async def get_visual_trends():
    # Data for frontend charts
    careers = ["Software Eng", "Data Science", "Cybersecurity", "Cloud Eng", "AI/ML"]
    salaries = [12, 14, 11, 13, 18]
    demand = [95, 92, 88, 90, 97]
    
    return {
        "labels": careers,
        "datasets": [
            {"label": "Avg salary (LPA)", "data": salaries},
            {"label": "Demand Score (%)", "data": demand}
        ]
    }

from scraper.collector import CareerScraper
scraper = CareerScraper()

@app.get("/web-search")
def web_search(query: str):
    info = scraper.search_career_info(query)
    return info
