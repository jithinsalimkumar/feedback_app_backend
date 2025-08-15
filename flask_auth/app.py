# app.py - Complete Flask application with sentiment analysis
import os
import pickle
import datetime
import sqlite3
import numpy as np
from functools import wraps
from flask import Flask, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash
import jwt

# For sentiment analysis - install these if not available:
# pip install scikit-learn textblob
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from textblob import TextBlob

# -------------------------
# Configuration
# -------------------------
APP_DB = "app.db"
EMOTION_MODEL_FILE = "emotion_model.pkl"
VECTORIZER_FILE = "tfidf_vectorizer.pkl"
SECRET_KEY = os.environ.get("FLASK_SECRET", "feedback@2025")

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY

# -------------------------
# Create and train sentiment model if not exists
# -------------------------
def create_sentiment_model():
    """Create and train a simple sentiment analysis model"""
    print("Creating sentiment analysis model...")
    
    # Sample training data
    sample_data = [
        ("This is amazing! I love it!", "positive"),
        ("Great product, highly recommend", "positive"),
        ("Excellent service and quality", "positive"),
        ("I'm so happy with this purchase", "positive"),
        ("Outstanding experience", "positive"),
        ("Perfect! Exactly what I needed", "positive"),
        ("Fantastic quality and fast delivery", "positive"),
        ("Best purchase I've made", "positive"),
        ("Love it! Will buy again", "positive"),
        ("Incredible value for money", "positive"),
        
        ("This is terrible", "negative"),
        ("Worst experience ever", "negative"),
        ("I hate this product", "negative"),
        ("Complete waste of money", "negative"),
        ("Very disappointed", "negative"),
        ("Awful quality, don't buy", "negative"),
        ("Terrible customer service", "negative"),
        ("Regret buying this", "negative"),
        ("Poor quality and overpriced", "negative"),
        ("Completely useless", "negative"),
        
        ("It's okay, nothing special", "neutral"),
        ("Average product", "neutral"),
        ("It works as expected", "neutral"),
        ("Not bad, not great", "neutral"),
        ("Decent quality", "neutral"),
        ("Standard product", "neutral"),
        ("Acceptable quality", "neutral"),
        ("Fair price for what you get", "neutral"),
        ("Does what it's supposed to do", "neutral"),
        ("Neither good nor bad", "neutral"),
    ]
    
    # Prepare data
    texts = [item[0] for item in sample_data]
    labels = [item[1] for item in sample_data]
    
    # Create TF-IDF vectorizer
    vectorizer = TfidfVectorizer(
        max_features=1000,
        stop_words='english',
        ngram_range=(1, 2),
        lowercase=True
    )
    
    # Transform texts
    X = vectorizer.fit_transform(texts)
    y = np.array(labels)
    
    # Train model
    model = MultinomialNB()
    model.fit(X, y)
    
    # Save model and vectorizer
    with open(EMOTION_MODEL_FILE, "wb") as f:
        pickle.dump(model, f)
    
    with open(VECTORIZER_FILE, "wb") as f:
        pickle.dump(vectorizer, f)
    
    print("✅ Sentiment model created and saved!")
    return model, vectorizer

# -------------------------
# Load or create sentiment model
# -------------------------
def load_pickle(path):
    if not os.path.exists(path):
        print(f"❌ File not found: {path}")
        return None
    
    try:
        with open(path, "rb") as f:
            obj = pickle.load(f)
        print(f"✅ Successfully loaded: {path}")
        return obj
    except Exception as e:
        print(f"❌ Failed to load {path}: {e}")
        return None

# Load models
print("Loading sentiment analysis models...")
sentiment_model = load_pickle(EMOTION_MODEL_FILE)
tfidf_vectorizer = load_pickle(VECTORIZER_FILE)

# Create models if they don't exist
if sentiment_model is None or tfidf_vectorizer is None:
    print("Creating new sentiment analysis model...")
    sentiment_model, tfidf_vectorizer = create_sentiment_model()

print("✅ Sentiment analysis ready!")

# -------------------------
# Sentiment prediction functions
# -------------------------
def predict_sentiment_ml(text):
    """Predict sentiment using trained ML model"""
    if not text or text.strip() == "":
        return "neutral"
    
    if sentiment_model is None or tfidf_vectorizer is None:
        return "Unknown"
    
    try:
        X = tfidf_vectorizer.transform([text])
        prediction = sentiment_model.predict(X)
        predicted_sentiment = str(prediction[0])
        
        print(f"💭 ML Sentiment: '{text[:50]}...' -> {predicted_sentiment}")
        return predicted_sentiment
        
    except Exception as e:
        print(f"❌ ML sentiment prediction error: {e}")
        return predict_sentiment_textblob(text)  # Fallback

def predict_sentiment_textblob(text):
    """Fallback sentiment analysis using TextBlob"""
    try:
        if not text or text.strip() == "":
            return "neutral"
            
        blob = TextBlob(text)
        polarity = blob.sentiment.polarity
        
        if polarity > 0.1:
            return "positive"
        elif polarity < -0.1:
            return "negative"
        else:
            return "neutral"
            
    except Exception as e:
        print(f"❌ TextBlob sentiment error: {e}")
        return "neutral"  # Safe default

def predict_sentiment(text):
    """Main sentiment prediction function"""
    # Try ML model first, fallback to TextBlob
    result = predict_sentiment_ml(text)
    if result == "Unknown":
        result = predict_sentiment_textblob(text)
    return result

# -------------------------
# Database helpers
# -------------------------
def get_db_connection():
    conn = getattr(g, "_database", None)
    if conn is None:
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
    print("✅ Database initialized.")

# Initialize database
init_db()

# -------------------------
# JWT helpers
# -------------------------
def create_token(payload_dict):
    if "exp" not in payload_dict:
        payload_dict["exp"] = datetime.datetime.utcnow() + datetime.timedelta(hours=2)
    
    token = jwt.encode(payload_dict, app.config["SECRET_KEY"], algorithm="HS256")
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
        
        user_id = data.get("user_id")
        is_admin = bool(data.get("is_admin", False))
        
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
            if is_admin and user_id == 0:
                user = {"id": 0, "email": "admin", "is_admin": True}
            else:
                return jsonify({"error": "Invalid token user"}), 401
        
        return f(current_user=user, token_data=data, *args, **kwargs)
    return decorated

# -------------------------
# Routes
# -------------------------
@app.route("/api", methods=["GET"])
def health():
    return jsonify({"message": "API server is running", "sentiment_model_loaded": sentiment_model is not None}), 200

@app.route("/signup", methods=["POST"])
def signup():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")
    is_admin = int(bool(data.get("is_admin", 0)))
    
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
        print(f"New user signed up: {email} | admin={bool(is_admin)}")
        return jsonify({"message": "User registered successfully"}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already exists"}), 400
    except Exception as e:
        print("Signup error:", e)
        return jsonify({"error": "Server error"}), 500

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")
    
    # Static admin login
    if email == "admin" and password == "admin123":
        token = create_token({"user_id": 0, "is_admin": True})
        print("Admin logged in (static admin)")
        return jsonify({"message": "Login successful", "token": token, "is_admin": True}), 200
    
    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400
    
    try:
        conn = get_db_connection()
        cur = conn.execute("SELECT id, email, password, is_admin FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        
        if not row:
            print(f"Login failed - user not found: {email}")
            return jsonify({"error": "Invalid credentials"}), 401
        
        stored_hash = row["password"]
        if not check_password_hash(stored_hash, password):
            print(f"Login failed - wrong password: {email}")
            return jsonify({"error": "Invalid credentials"}), 401
        
        token = create_token({"user_id": row["id"], "is_admin": bool(row["is_admin"])})
        print(f"Login successful for: {email} | admin={bool(row['is_admin'])}")
        return jsonify({"message": "Login successful", "token": token, "is_admin": bool(row["is_admin"])}), 200
        
    except Exception as e:
        print("Login error:", e)
        return jsonify({"error": "Server error"}), 500

@app.route("/feedback", methods=["POST"])
@token_required
def submit_feedback(current_user, token_data):
    data = request.get_json() or {}
    rating = data.get("rating")
    comment = data.get("comment")
    
    if comment is None or rating is None:
        return jsonify({"error": "rating and comment are required"}), 400
    
    # Predict sentiment
    predicted = predict_sentiment(comment)
    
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
        print("Feedback save error:", e)
        return jsonify({"error": "Server error"}), 500

@app.route("/admin/feedback", methods=["GET"])
@token_required
def admin_feedback(current_user, token_data):
    if not current_user.get("is_admin"):
        return jsonify({"error": "Access denied: admin only"}), 403
    
    try:
        conn = get_db_connection()
        cur = conn.execute("SELECT id, user_id, email, rating, comment, sentiment, created_at FROM feedback ORDER BY created_at DESC")
        rows = cur.fetchall()
        feedback_list = [dict(r) for r in rows]
        
        # Summary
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
        
        print(f"Admin dashboard requested by {current_user.get('email')}")
        return jsonify({"summary": summary, "reviews": feedback_list}), 200
        
    except Exception as e:
        print("Admin feedback error:", e)
        return jsonify({"error": "Server error"}), 500

@app.route("/profile", methods=["GET"])
@token_required
def profile(current_user, token_data):
    return jsonify({
        "id": current_user["id"],
        "email": current_user.get("email"),
        "is_admin": current_user.get("is_admin")
    }), 200

# -------------------------
# Test sentiment endpoint (optional)
# -------------------------
@app.route("/test-sentiment", methods=["POST"])
def test_sentiment():
    """Test endpoint to check sentiment prediction"""
    data = request.get_json() or {}
    text = data.get("text", "")
    
    if not text:
        return jsonify({"error": "Text required"}), 400
    
    sentiment = predict_sentiment(text)
    
    # Also get TextBlob sentiment for comparison
    try:
        blob = TextBlob(text)
        textblob_sentiment = "positive" if blob.sentiment.polarity > 0.1 else "negative" if blob.sentiment.polarity < -0.1 else "neutral"
        textblob_polarity = blob.sentiment.polarity
    except:
        textblob_sentiment = "error"
        textblob_polarity = 0
    
    return jsonify({
        "text": text,
        "predicted_sentiment": sentiment,
        "textblob_sentiment": textblob_sentiment,
        "textblob_polarity": textblob_polarity
    })

# -------------------------
# Run
# -------------------------
if __name__ == "__main__":
    print("🚀 Starting Flask server with sentiment analysis...")
    print("📊 Sentiment model status:", "✅ Ready" if sentiment_model else "❌ Not loaded")
    print("🔑 Admin login: email='admin', password='admin123'")
    print("🧪 Test sentiment at: POST /test-sentiment with {'text': 'your text here'}")
    app.run(debug=True)