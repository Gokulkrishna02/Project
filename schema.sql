-- Database Schema for Career Guidance AI (v2)

-- 1. Users table
CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    gender VARCHAR(50),
    date_of_birth DATE,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Student Profiles table
CREATE TABLE IF NOT EXISTS student_profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    education_level VARCHAR(100),
    class_or_degree VARCHAR(100),
    stream VARCHAR(100),
    marks DECIMAL(5, 2),
    category VARCHAR(50),
    interest_area VARCHAR(255),
    location_preference VARCHAR(255),
    career_goal TEXT,
    budget_lpa DECIMAL(10, 2) DEFAULT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Courses table
CREATE TABLE IF NOT EXISTS courses (
    course_id SERIAL PRIMARY KEY,
    course_name VARCHAR(255) UNIQUE NOT NULL,
    stream VARCHAR(100),
    degree VARCHAR(100)
);

-- 4. Colleges table
CREATE TABLE IF NOT EXISTS colleges (
    college_id SERIAL PRIMARY KEY,
    college_name VARCHAR(255) UNIQUE NOT NULL,
    location VARCHAR(255)
);

-- 5. Cutoffs table
CREATE TABLE IF NOT EXISTS cutoffs (
    cutoff_id SERIAL PRIMARY KEY,
    college_id INTEGER REFERENCES colleges(college_id) ON DELETE CASCADE,
    course_id INTEGER REFERENCES courses(course_id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    category VARCHAR(50) NOT NULL,
    cutoff_mark DECIMAL(10, 2) NOT NULL
);

-- 6. Placements table
CREATE TABLE IF NOT EXISTS placements (
    placement_id SERIAL PRIMARY KEY,
    college_id INTEGER REFERENCES colleges(college_id) ON DELETE CASCADE,
    course_id INTEGER REFERENCES courses(course_id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    avg_package_lpa DECIMAL(10, 2),
    placement_percentage DECIMAL(5, 2)
);

-- 7. Careers table (extended with demand/growth scores)
CREATE TABLE IF NOT EXISTS careers (
    career_id SERIAL PRIMARY KEY,
    career_name VARCHAR(255) UNIQUE NOT NULL,
    avg_salary_lpa DECIMAL(10, 2),
    demand_score INTEGER DEFAULT 70,
    growth_score INTEGER DEFAULT 70
);

-- 8. Course-Careers mapping
CREATE TABLE IF NOT EXISTS course_careers (
    course_id INTEGER REFERENCES courses(course_id) ON DELETE CASCADE,
    career_id INTEGER REFERENCES careers(career_id) ON DELETE CASCADE,
    PRIMARY KEY (course_id, career_id)
);

-- 9. Skills table
CREATE TABLE IF NOT EXISTS skills (
    skill_id SERIAL PRIMARY KEY,
    skill_name VARCHAR(100) UNIQUE NOT NULL
);

-- 10. Career-Skills mapping
CREATE TABLE IF NOT EXISTS career_skills (
    career_id INTEGER REFERENCES careers(career_id) ON DELETE CASCADE,
    skill_id INTEGER REFERENCES skills(skill_id) ON DELETE CASCADE,
    importance_level INTEGER DEFAULT 1,
    PRIMARY KEY (career_id, skill_id)
);

-- 11. Chat Sessions
CREATE TABLE IF NOT EXISTS chat_sessions (
    session_id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
    title VARCHAR(255) DEFAULT 'New Chat',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 12. Chat Messages
CREATE TABLE IF NOT EXISTS chat_messages (
    message_id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES chat_sessions(session_id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL, -- 'user' or 'assistant'
    message TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 13. Student Skills (current knowledge)
CREATE TABLE IF NOT EXISTS student_skills (
    user_id INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
    skill_id INTEGER REFERENCES skills(skill_id) ON DELETE CASCADE,
    added_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, skill_id)
);

-- 14. AI Feedback (NEW: user rates AI responses)
CREATE TABLE IF NOT EXISTS ai_feedback (
    feedback_id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
    session_id INTEGER REFERENCES chat_sessions(session_id) ON DELETE CASCADE,
    rating INTEGER CHECK (rating >= 1 AND rating <= 5),
    comment TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 15. Skill Progress History (NEW: dynamic profile evolution)
CREATE TABLE IF NOT EXISTS skill_progress (
    progress_id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
    skill_id INTEGER REFERENCES skills(skill_id) ON DELETE CASCADE,
    proficiency_level INTEGER DEFAULT 1 CHECK (proficiency_level BETWEEN 1 AND 5),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 16. Skill Topics (NEW: breaking down skills into learnable chunks)
CREATE TABLE IF NOT EXISTS skill_topics (
    topic_id SERIAL PRIMARY KEY,
    skill_id INTEGER REFERENCES skills(skill_id) ON DELETE CASCADE,
    topic_name VARCHAR(255) NOT NULL,
    difficulty_level VARCHAR(50) DEFAULT 'Beginner', -- Beginner, Intermediate, Advanced
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 17. Student Topic Progress
CREATE TABLE IF NOT EXISTS student_topic_progress (
    user_id INTEGER REFERENCES users(user_id) ON DELETE CASCADE,
    topic_id INTEGER REFERENCES skill_topics(topic_id) ON DELETE CASCADE,
    is_completed BOOLEAN DEFAULT FALSE,
    completed_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (user_id, topic_id)
);

-- Migration helpers
ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS budget_lpa DECIMAL(10, 2);
ALTER TABLE careers ADD COLUMN IF NOT EXISTS demand_score INTEGER DEFAULT 70;
ALTER TABLE careers ADD COLUMN IF NOT EXISTS growth_score INTEGER DEFAULT 70;
ALTER TABLE careers ADD COLUMN IF NOT EXISTS career_description TEXT;

-- 18. Constraints for Upserts
ALTER TABLE skill_progress DROP CONSTRAINT IF EXISTS skill_progress_user_id_skill_id_key;
ALTER TABLE skill_progress ADD CONSTRAINT skill_progress_user_id_skill_id_key UNIQUE (user_id, skill_id);
