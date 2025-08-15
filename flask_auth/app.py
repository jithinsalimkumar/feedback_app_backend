from flask import Flask, request, jsonify
import sqlite3
import jwt
import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'feedbackapp@2025'

def get_db_connection():
    print("Connecting to database...")
    conn = sqlite3.connect('users.db')
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()
    print("Database initialized successfully.")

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
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users (email, password) VALUES (?, ?)", (email, password))
        conn.commit()
        conn.close()
        print(f"New user signed up: {email}")
        return jsonify({"message": "Signup successful"}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists"}), 400

# ---------------------------
# Login API with JWT Token
# ---------------------------
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email = ? AND password = ?", (email, password))
    user = cursor.fetchone()
    conn.close()

    if user:
        print(f"Login successful for: {email}")

        # Create JWT Token (valid for 1 hour)
        token = jwt.encode(
            {
                'email': email,
                'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=1)
            },
            app.config['SECRET_KEY'],
            algorithm="HS256"
        )

        return jsonify({"message": "Login successful", "token": token}), 200
    else:
        print(f"Login failed for: {email}")
        return jsonify({"error": "Invalid email or password"}), 401

# ---------------------------
# Run Flask
# ---------------------------
if __name__ == '__main__':
    print("Starting Flask server...")
    app.run(debug=True)
