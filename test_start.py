import uvicorn
from main import app

if __name__ == "__main__":
    print("Starting server check...")
    try:
        uvicorn.run(app, host="127.0.0.1", port=8000)
    except Exception as e:
        print(f"Server failed to start: {e}")
