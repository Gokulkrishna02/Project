import ollama
try:
    models = ollama.list()
    print("Ollama connection successful!")
    print(models)
except Exception as e:
    print(f"Ollama connection failed: {e}")
