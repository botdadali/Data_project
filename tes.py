from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "AMAN 🔥"

app.run(debug=True, port=5050)