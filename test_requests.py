import requests

TOKEN = "8631281500:AAGpiw-WjOuO0V2FODJk44L8qwFSM98NdlA"

url = f"http://api.telegram.org/bot{TOKEN}/getMe"
try:
    response = requests.get(url, timeout=30)
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
except Exception as e:
    print(f"Error: {e}")