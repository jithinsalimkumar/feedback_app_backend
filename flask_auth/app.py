from flask import Flask, request, jsonify
import sqlite3

app = Flask(__name__)

# ---------------------------
# Database Setup with Console Log
# ---------------------------
def get_db_connection():
    print("📡 Connecting to database...")  # Console message
    conn = sqlite3.connect('users.db')
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Database initialized successfully.")

init_db()

# ---------------------------
# Health Check Route
# ---------------------------
@app.route('/api', methods=['GET'])
def api_status():
    return jsonify({"message": "API server is running"}), 200

# ---------------------------
# Signup API
# ---------------------------
@app.route('/signup', methods=['POST'])
def signup():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
        conn.commit()
        conn.close()
        print(f"🆕 New user signed up: {username}")
        return jsonify({"message": "Signup successful"}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Username already exists"}), 400

# ---------------------------
# Login API
# ---------------------------
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ? AND password = ?", (username, password))
    user = cursor.fetchone()
    conn.close()

    if user:
        print(f"✅ Login successful for user: {username}")
        return jsonify({"message": "Login successful"}), 200
    else:
        print(f"❌ Login failed for user: {username}")
        return jsonify({"error": "Invalid username or password"}), 401

# ---------------------------
# Run Flask
# ---------------------------
if __name__ == '__main__':
    print("🚀 Starting Flask server...")
    app.run(debug=True)
