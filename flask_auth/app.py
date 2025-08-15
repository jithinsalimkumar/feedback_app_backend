# app.py
import os
import pickle
import datetime
import sqlite3
from functools import wraps

from flask import Flask, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash
import jwt

# -------------------------
# Configuration
# -------------------------
APP_DB = "app.db"  # sqlite file
EMOTION_MODEL_FILE = "emotion_model.pkl"
VECTORIZER_FILE = "tfidf_vectorizer.pkl"
SECRET_KEY = os.environ.get("FLASK_SECRET", "replace_this_with_a_strong_secret")

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY

# -------------------------
# Load model & vectorizer
# -------------------------
def load_pickle(path):
    try:
        with open(path, "rb") as f:
            obj = pickle.load(f)
        print(f"✅ Loaded: {path}")
        return obj
    except Exception as e:
        print(f"❌ Failed to load {path}: {e}")
        return None

sentiment_model = load_pickle(EMOTION_MODEL_FILE)
tfidf_vectorizer = load_pickle(VECTORIZER_FILE)

# -------------------------
# DB helpers
# -------------------------
def get_db_connection():
    # reuse connection per-request via flask.g
    conn = getattr(g, "_database", None)
    if conn is None:
        print("📡 Connecting to database...")
        conn = sqlite3.connect(APP_DB)
        conn.row_factory = sqlite3.Row
        g._database = conn
    return conn

@app.teardown_appcontext
def close_db_connection(exception):
    conn = getattr(g, "_database", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(APP_DB)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            email TEXT,
            rating INTEGER,
            comment TEXT,
            sentiment TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
    print("✅ Database (tables) initialized.")

# initialize DB on startup
init_db()

# -------------------------
# JWT helpers
# -------------------------
def create_token(payload_dict):
    # adds expiry if not present
    if "exp" not in payload_dict:
        payload_dict["exp"] = datetime.datetime.utcnow() + datetime.timedelta(hours=2)
    token = jwt.encode(payload_dict, app.config["SECRET_KEY"], algorithm="HS256")
    # PyJWT >=2 returns str, older versions bytes — ensure string
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    return token

def decode_token(token):
    try:
        data = jwt.decode(token, app.config["SECRET_KEY"], algorithms=["HS256"])
        return data
    except jwt.ExpiredSignatureError:
        return {"error": "Token expired"}
    except jwt.InvalidTokenError:
        return {"error": "Invalid token"}

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", None)
        if not auth_header:
            return jsonify({"error": "Authorization header missing"}), 401
        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({"error": "Invalid Authorization header format. Use: Bearer <token>"}), 401
        token = parts[1]
        data = decode_token(token)
        if isinstance(data, dict) and "error" in data:
            return jsonify({"error": data["error"]}), 401

        # If token corresponds to static admin, we will see is_admin True and user_id 0
        user_id = data.get("user_id")
        is_admin = bool(data.get("is_admin", False))

        # load user if user_id > 0
        user = None
        if user_id and user_id != 0:
            conn = get_db_connection()
            cur = conn.execute("SELECT id, email, is_admin FROM users WHERE id = ?", (user_id,))
            row = cur.fetchone()
            if row:
                user = {"id": row["id"], "email": row["email"], "is_admin": bool(row["is_admin"])}
            else:
                return jsonify({"error": "User not found"}), 401
        else:
            # static admin token: represent as user-like dict
            if is_admin and user_id == 0:
                user = {"id": 0, "email": "admin", "is_admin": True}
            else:
                return jsonify({"error": "Invalid token user"}), 401

        # attach to kwargs
        return f(current_user=user, token_data=data, *args, **kwargs)
    return decorated

# -------------------------
# Routes
# -------------------------
@app.route("/api", methods=["GET"])
def health():
    return jsonify({"message": "API server is running"}), 200

# -------------------------
# Signup
# -------------------------
@app.route("/signup", methods=["POST"])
def signup():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")
    is_admin = int(bool(data.get("is_admin", 0)))  # optional

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    hashed = generate_password_hash(password)
    try:
        conn = get_db_connection()
        cur = conn.execute(
            "INSERT INTO users (email, password, is_admin) VALUES (?, ?, ?)",
            (email, hashed, is_admin)
        )
        conn.commit()
        print(f"🆕 New user signed up: {email} | admin={bool(is_admin)}")
        return jsonify({"message": "User registered successfully"}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists"}), 400
    except Exception as e:
        print("❌ Signup error:", e)
        return jsonify({"error": "Server error"}), 500

# -------------------------
# Login (normal users + static admin)
# -------------------------
@app.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")

    if email == "admin" and password == "admin123":
        # static admin login
        token = create_token({"user_id": 0, "is_admin": True})
        print("🔐 Admin logged in (static admin)")
        return jsonify({"message": "Login successful", "token": token, "is_admin": True}), 200

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    try:
        conn = get_db_connection()
        cur = conn.execute("SELECT id, email, password, is_admin FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        if not row:
            print(f"❌ Login failed - user not found: {email}")
            return jsonify({"error": "Invalid credentials"}), 401

        stored_hash = row["password"]
        if not check_password_hash(stored_hash, password):
            print(f"❌ Login failed - wrong password: {email}")
            return jsonify({"error": "Invalid credentials"}), 401

        token = create_token({"user_id": row["id"], "is_admin": bool(row["is_admin"])})
        print(f"✅ Login successful for: {email} | admin={bool(row['is_admin'])}")
        return jsonify({"message": "Login successful", "token": token, "is_admin": bool(row["is_admin"])}), 200

    except Exception as e:
        print("❌ Login error:", e)
        return jsonify({"error": "Server error"}), 500

# -------------------------
# Feedback submission (requires token)
# Body: { "rating": int, "comment": str }
# -------------------------
@app.route("/feedback", methods=["POST"])
@token_required
def submit_feedback(current_user, token_data):
    data = request.get_json() or {}
    rating = data.get("rating")
    comment = data.get("comment")

    if comment is None or rating is None:
        return jsonify({"error": "rating and comment are required"}), 400

    # Predict sentiment using loaded model+vectorizer
    try:
        if sentiment_model is None or tfidf_vectorizer is None:
            print("⚠️ Model or vectorizer not loaded; cannot predict sentiment.")
            predicted = "Unknown"
        else:
            X = tfidf_vectorizer.transform([comment])
            pred = sentiment_model.predict(X)
            # pred might be an array of labels; pick first
            predicted = str(pred[0])
    except Exception as e:
        print("❌ Sentiment prediction error:", e)
        predicted = "Unknown"

    try:
        conn = get_db_connection()
        conn.execute(
            "INSERT INTO feedback (user_id, email, rating, comment, sentiment) VALUES (?, ?, ?, ?, ?)",
            (current_user["id"], current_user.get("email"), rating, comment, predicted)
        )
        conn.commit()
        print(f"📝 Feedback saved by {current_user.get('email')} | sentiment={predicted}")
        return jsonify({"message": "Feedback submitted", "predicted_sentiment": predicted}), 201
    except Exception as e:
        print("❌ Feedback save error:", e)
        return jsonify({"error": "Server error"}), 500

# -------------------------
# Admin: view all feedback + summary
# -------------------------
@app.route("/admin/feedback", methods=["GET"])
@token_required
def admin_feedback(current_user, token_data):
    # allow only admin tokens (either static admin or DB admin)
    if not current_user.get("is_admin"):
        return jsonify({"error": "Access denied: admin only"}), 403

    try:
        conn = get_db_connection()
        cur = conn.execute("SELECT id, user_id, email, rating, comment, sentiment, created_at FROM feedback ORDER BY created_at DESC")
        rows = cur.fetchall()
        feedback_list = [dict(r) for r in rows]

        # summary
        total = len(feedback_list)
        pos = sum(1 for f in feedback_list if str(f.get("sentiment")).lower() == "positive")
        neg = sum(1 for f in feedback_list if str(f.get("sentiment")).lower() == "negative")
        neutral = sum(1 for f in feedback_list if str(f.get("sentiment")).lower() == "neutral")
        unknown = total - (pos + neg + neutral)

        summary = {
            "total_reviews": total,
            "positive": pos,
            "negative": neg,
            "neutral": neutral,
            "unknown": unknown
        }

        print(f"📊 Admin dashboard requested by {current_user.get('email')}")
        return jsonify({"summary": summary, "reviews": feedback_list}), 200
    except Exception as e:
        print("❌ Admin feedback error:", e)
        return jsonify({"error": "Server error"}), 500

# -------------------------
# Optionally: a protected user profile route
# -------------------------
@app.route("/profile", methods=["GET"])
@token_required
def profile(current_user, token_data):
    # return user info (safe)
    return jsonify({
        "id": current_user["id"],
        "email": current_user.get("email"),
        "is_admin": current_user.get("is_admin")
    }), 200

# -------------------------
# Run
# -------------------------
if __name__ == "__main__":
    print("🚀 Starting Flask server...")
    app.run(debug=True)
