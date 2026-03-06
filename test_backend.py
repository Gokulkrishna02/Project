import requests
import json

URL = "http://127.0.0.1:8000"

def test_login():
    payload = {"email": "test@example.com", "password": "password"}
    # Since I don't know a valid user, I'll just check if the endpoint responds
    try:
        res = requests.post(f"{URL}/auth/login", json=payload)
        print(f"Login response: {res.status_code}")
        print(res.text)
    except Exception as e:
        print(f"Login failed: {e}")

def test_chat():
    # Chat with an existing session (if possible) or just test the response
    # The error was in chat_with_ai
    try:
        # Looking for a valid session_id from the database check
        # But for now, let's just trigger it with something invalid to see the error type
        res = requests.post(f"{URL}/chat/1?message=hello")
        print(f"Chat response: {res.status_code}")
        print(res.text)
    except Exception as e:
        print(f"Chat failed: {e}")

if __name__ == "__main__":
    test_login()
    test_chat()
