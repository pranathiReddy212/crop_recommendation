from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from pymongo import MongoClient
from werkzeug.security import generate_password_hash, check_password_hash
from bson import ObjectId
from dotenv import load_dotenv
import datetime
import os

load_dotenv()  # Load .env file for local development

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', os.urandom(24))

# MongoDB Setup — uses MONGO_URI env variable on Render, localhost for local dev
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/')

try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = client['crop_recommendation_db']
    recommendations_col = db['recommendations']
    users_col = db['users']
    contacts_col = db['contacts']
    farmers_col = db['farmers']
    client.server_info()
    print("✅ Connected to MongoDB successfully!")
except Exception as e:
    print(f"❌ Could not connect to MongoDB: {e}")
    recommendations_col = None
    users_col = None
    contacts_col = None
    farmers_col = None


# ─────────────────────────────────────────────
# CROP SCHEDULE (Day-based Activity Alerts)
# ─────────────────────────────────────────────
CROP_SCHEDULE = {
    "Rice": {
        5:  ("💧", "First light irrigation", "Water the field lightly after transplanting."),
        10: ("🌿", "Apply Nitrogen fertilizer (Urea)", "Add 25 kg/acre of urea to boost early growth."),
        20: ("🐛", "First pest inspection", "Check for stem borer and apply neem spray if needed."),
        30: ("💧", "Second irrigation", "Ensure standing water of 5 cm in the field."),
        45: ("🧪", "Apply phosphorus (DAP)", "Add DAP fertilizer to strengthen root system."),
        60: ("🐛", "Spray pest control (BPH)", "Apply insecticide against Brown Plant Hopper."),
        75: ("💧", "Third irrigation", "Maintain water level carefully before flowering."),
        90: ("🌸", "Flowering stage — do not disturb", "Avoid spraying chemicals during this phase."),
        105:("🧪", "Apply potash (MOP)", "Add 20 kg/acre potash to improve grain quality."),
        115:("🌾", "Drain field for harvest", "Stop irrigation and allow field to dry for 10 days."),
        120:("🚜", "Harvest time!", "Crop is ready. Arrange harvester and storage."),
    },
    "Wheat": {
        7:  ("💧", "First irrigation (Crown Root)", "Critical irrigation at Crown Root Initiation stage."),
        15: ("🌿", "Apply Urea top dressing", "Broadcast 40 kg/acre urea after first irrigation."),
        25: ("🐛", "Weed control", "Apply herbicide to control broad-leaf weeds."),
        40: ("💧", "Second irrigation (Tillering)", "Water at tillering stage for better yield."),
        55: ("💧", "Third irrigation (Jointing)", "Provide irrigation at jointing stage."),
        70: ("🧪", "Apply foliar spray (Zinc)", "Zinc spray improves grain filling."),
        85: ("💧", "Fourth irrigation (Flowering)", "Very important irrigation before flowering."),
        100:("🌸", "Flowering — monitor for rust", "Watch for yellow rust and apply fungicide if spotted."),
        110:("💧", "Fifth irrigation (Grain filling)", "Last irrigation for grain development."),
        120:("🌾", "Prepare for harvest", "Allow crop to dry, check moisture content."),
    },
    "Maize": {
        5:  ("💧", "First irrigation", "Water gently to ensure seed germination."),
        15: ("🌿", "Apply starter fertilizer", "Add NPK 10:26:26 at 25 kg/acre."),
        25: ("🐛", "Check for Fall Army Worm", "Inspect whorl and apply chlorpyrifos if infected."),
        35: ("🌿", "Apply Urea (side dressing)", "Apply 30 kg/acre urea near plant base."),
        50: ("💧", "Critical irrigation (Tasseling)", "Do not miss this irrigation — affects yield."),
        60: ("🌸", "Pollination stage", "Avoid disturbing plants; do not spray pesticides."),
        75: ("🧪", "Apply potash", "Add 15 kg/acre MOP for grain hardening."),
        90: ("🌾", "Check grain moisture", "Harvest when moisture drops below 25%."),
    },
    "Cotton": {
        10: ("💧", "First irrigation", "Light irrigation to help seedlings establish."),
        20: ("🌿", "Apply DAP fertilizer", "50 kg/acre DAP for early root development."),
        30: ("🐛", "Aphid/Jassid inspection", "Spray imidacloprid if pest population is high."),
        45: ("💧", "Irrigation at squaring", "Water when squares (flower buds) appear."),
        55: ("🌿", "Apply Urea split dose", "Second split of nitrogen for boll development."),
        70: ("🐛", "Bollworm control", "Apply spinosad or emamectin benzoate spray."),
        90: ("💧", "Irrigation at boll opening", "Maintain moisture for uniform boll opening."),
        110:("🧪", "Defoliation (optional)", "Use defoliant for easier picking."),
        130:("🚜", "First picking", "Pick mature, open bolls to maintain quality."),
        160:("🚜", "Second/Final picking", "Complete harvest and prepare field for next crop."),
    },
    "Sugarcane": {
        15: ("💧", "First irrigation", "Water to help ratoons or planted cane establish."),
        30: ("🌿", "Apply Nitrogen (Urea)", "60 kg/acre urea as basal dose."),
        60: ("🐛", "Pyrilla pest inspection", "Check for pyrilla and apply appropriate spray."),
        90: ("🌿", "Second Nitrogen dose", "Apply 40 kg/acre urea for cane elongation."),
        120:("💧", "Irrigation — peak growth", "Ensure adequate moisture during grand growth phase."),
        180:("🧪", "Apply potash + micronutrients", "For sugar content improvement."),
        270:("🐛", "Top borer control", "Apply carbofuran granules if borer attack found."),
        330:("🌾", "Prepare for harvest", "Stop irrigation 4 weeks before cutting."),
        365:("🚜", "Harvest!", "Cut at ground level. Ratoon crop will follow."),
    },
    "Potato": {
        10: ("💧", "First irrigation", "Light sprinkle irrigation after planting."),
        20: ("🌿", "Earthing up + Urea", "Mound soil around plants, apply 20 kg/acre urea."),
        30: ("🐛", "Late blight monitoring", "Watch for brown patches, apply mancozeb spray."),
        40: ("💧", "Irrigation at stolon stage", "Critical moisture for tuber initiation."),
        55: ("🧪", "Foliar spray (Boron + Zinc)", "Improves tuber size and skin quality."),
        70: ("💧", "Irrigation at tuber bulking", "Most important for final yield."),
        80: ("🐛", "Final pest check", "Check for aphids that spread virus."),
        90: ("🌾", "Haulm killing / desiccation", "Stop irrigation and cut foliage."),
        100:("🚜", "Harvest!", "Dig carefully to avoid tuber damage."),
    },
    "Tomato": {
        7:  ("💧", "First irrigation", "Water transplants gently to establish roots."),
        15: ("🌿", "Apply starter fertilizer", "NPK 19:19:19 at 5g/litre foliar spray."),
        25: ("🐛", "Whitefly/Thrips control", "Spray imidacloprid + neem oil mixture."),
        35: ("🌸", "Flower set — apply calcium", "Calcium nitrate spray prevents blossom-end rot."),
        45: ("💧", "Drip irrigation (consistent)", "Maintain steady moisture to prevent cracking."),
        55: ("🧪", "Apply potassium sulfate", "For fruit firmness and colour."),
        65: ("🐛", "Fruit borer control", "Apply spinosad or biological Bt spray."),
        75: ("🚜", "First harvest", "Pick at 80% colour development for market."),
        90: ("🚜", "Continue picking every 5-7 days", "Regular picking improves total yield."),
    },
}

CROP_DURATIONS = {
    "Rice": 125, "Wheat": 125, "Maize": 95, "Cotton": 165,
    "Sugarcane": 365, "Potato": 105, "Tomato": 95
}

def get_crop_alerts(crop_name, start_date):
    """
    Given a crop and start date, return:
    - days_elapsed
    - total_duration
    - all tasks (with status: done/today/upcoming)
    - today's specific task
    """
    today = datetime.date.today()
    if isinstance(start_date, datetime.datetime):
        start = start_date.date()
    else:
        start = start_date

    days_elapsed = (today - start).days
    duration = CROP_DURATIONS.get(crop_name, 120)
    schedule = CROP_SCHEDULE.get(crop_name, {})

    tasks = []
    today_task = None
    for day, (icon, title, detail) in sorted(schedule.items()):
        if days_elapsed > day + 2:
            status = "done"
        elif abs(days_elapsed - day) <= 2:
            status = "today"
            today_task = {"icon": icon, "title": title, "detail": detail, "day": day}
        else:
            status = "upcoming"
        tasks.append({
            "day": day,
            "icon": icon,
            "title": title,
            "detail": detail,
            "status": status
        })

    progress = min(100, round((days_elapsed / duration) * 100))
    days_remaining = max(0, duration - days_elapsed)

    return {
        "days_elapsed": days_elapsed,
        "duration": duration,
        "progress": progress,
        "days_remaining": days_remaining,
        "tasks": tasks,
        "today_task": today_task
    }


# ─────────────────────────────────────────────
# RECOMMENDATION LOGIC
# ─────────────────────────────────────────────
def get_recommendation_logic(temp, rainfall, ph, skill='beginner', farming='any'):
    crops_pool = [
        {"name": "Rice",      "temp": (20,35), "rainfall": (150,300), "ph": (5.0,7.0), "season": "Kharif",      "yield": "2.5-4.0", "profit": "₹35,000 - ₹50,000",   "risk": "Low",    "rotation": "Legumes / Pulses",  "price": "₹1,900/quintal", "icon": "🌾", "organic": "Use Neem Cake & Azolla",        "demand": "High"},
        {"name": "Wheat",     "temp": (15,25), "rainfall": (40,100),  "ph": (6.0,7.5), "season": "Rabi",        "yield": "3.0-5.0", "profit": "₹40,000 - ₹60,000",   "risk": "Medium", "rotation": "Maize / Cotton",    "price": "₹2,015/quintal", "icon": "🍞", "organic": "Vermicompost & FYM",            "demand": "Stable"},
        {"name": "Maize",     "temp": (18,30), "rainfall": (50,100),  "ph": (5.5,7.5), "season": "Kharif",      "yield": "2.0-3.5", "profit": "₹25,000 - ₹35,000",   "risk": "Low",    "rotation": "Wheat / Barley",    "price": "₹1,870/quintal", "icon": "🌽", "organic": "Green Manuring",                "demand": "Moderate"},
        {"name": "Cotton",    "temp": (22,32), "rainfall": (60,120),  "ph": (5.5,8.5), "season": "Kharif",      "yield": "1.5-2.5", "profit": "₹60,000 - ₹90,000",   "risk": "High",   "rotation": "Soybean / Maize",   "price": "₹6,025/quintal", "icon": "👕", "organic": "Bird Perches & Pheromones",     "demand": "Very High"},
        {"name": "Sugarcane", "temp": (25,35), "rainfall": (150,250), "ph": (5.0,8.5), "season": "Annual",      "yield": "60-80",   "profit": "₹80,000 - ₹1,20,000", "risk": "Medium", "rotation": "Wheat / Legumes",   "price": "₹2,850/ton",     "icon": "🍭", "organic": "Trash Mulching",                "demand": "Stable"},
        {"name": "Potato",    "temp": (15,20), "rainfall": (40,80),   "ph": (5.0,6.5), "season": "Rabi",        "yield": "15-25",   "profit": "₹45,000 - ₹70,000",   "risk": "Medium", "rotation": "Cereal Crops",      "price": "₹1,200/quintal", "icon": "🥔", "organic": "Panchagavya spray",             "demand": "Seasonal High"},
        {"name": "Tomato",    "temp": (20,28), "rainfall": (60,100),  "ph": (6.0,7.0), "season": "Year-round",  "yield": "10-15",   "profit": "₹50,000 - ₹85,000",   "risk": "High",   "rotation": "Onions / Beans",    "price": "₹2,500/quintal", "icon": "🍅", "organic": "Trichoderma viride",            "demand": "Fluctuating"},
    ]

    results = []
    for crop in crops_pool:
        if skill == 'beginner' and crop['risk'] == 'High':
            continue
        score = 0
        if crop["temp"][0] <= temp <= crop["temp"][1]:       score += 30
        else: score += max(0, 30 - abs(temp - sum(crop["temp"])/2))
        if crop["rainfall"][0] <= rainfall <= crop["rainfall"][1]: score += 30
        else: score += max(0, 30 - abs(rainfall - sum(crop["rainfall"])/2) * 0.5)
        if crop["ph"][0] <= ph <= crop["ph"][1]:             score += 40
        else: score += max(0, 40 - abs(ph - sum(crop["ph"])/2) * 5)
        if farming == 'organic': score *= 1.1
        suitability = round(min(100, score), 1)
        if suitability > 40:
            results.append({
                "name": crop["name"], "score": suitability, "yield": crop["yield"],
                "profit": crop["profit"], "risk": crop["risk"], "rotation": crop["rotation"],
                "price": crop["price"], "icon": crop["icon"], "organic_tips": crop["organic"],
                "demand_status": crop["demand"],
                "desc": f"Perfect for {skill} farmers with {ph} pH soil.",
                "soil_alert": "Warning: Avoid repeating this crop if planted last season!" if ph < 5.5 else "Soil health looks stable."
            })
    return sorted(results, key=lambda x: x['score'], reverse=True)[:5]


# ─────────────────────────────────────────────
# CORE ROUTES
# ─────────────────────────────────────────────
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/calendar')
def calendar():
    return render_template('calendar.html')

@app.route('/schemes')
def schemes():
    return render_template('schemes.html')

@app.route('/news')
def news():
    return render_template('news.html')

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/help')
def help_page():
    return render_template('help.html')


# ─────────────────────────────────────────────
# AUTH ROUTES
# ─────────────────────────────────────────────
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name     = request.form.get('name')
        email    = request.form.get('email')
        password = request.form.get('password')
        if users_col.find_one({"email": email}):
            flash("Email already exists!", "danger")
            return redirect(url_for('signup'))
        hashed_password = generate_password_hash(password)
        users_col.insert_one({"name": name, "email": email, "password": hashed_password, "created_at": datetime.datetime.now()})
        flash("Account created! Please login.", "success")
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form.get('email')
        password = request.form.get('password')
        user = users_col.find_one({"email": email})
        if user and check_password_hash(user['password'], password):
            session['user_id']   = str(user['_id'])
            session['user_name'] = user['name']
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for('home'))
        else:
            flash("Invalid email or password!", "danger")
            return redirect(url_for('login'))
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for('home'))


# ─────────────────────────────────────────────
# RECOMMENDATION ROUTES
# ─────────────────────────────────────────────
@app.route('/recommend')
def recommend():
    if 'user_id' not in session:
        flash("Please login to access the recommendation system.", "warning")
        return redirect(url_for('login'))
    return render_template('recommend.html')

@app.route('/predict', methods=['POST'])
def predict():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    try:
        temp     = float(request.form.get('temperature', 25))
        rainfall = float(request.form.get('rainfall', 100))
        ph       = float(request.form.get('ph', 6.5))
        skill    = request.form.get('skill_level', 'beginner')
        farming  = request.form.get('farming_type', 'any')
        results  = get_recommendation_logic(temp, rainfall, ph, skill, farming)
        inputs   = {"temperature": temp, "rainfall": rainfall, "ph": ph, "plot": request.form.get('plot_id', 'Main Field')}
        if recommendations_col is not None:
            recommendations_col.insert_one({"user_id": session['user_id'], "inputs": inputs, "recommendations": results, "timestamp": datetime.datetime.now()})
        return render_template('result.html', results=results, inputs=inputs)
    except Exception as e:
        return f"An error occurred: {e}"


# ─────────────────────────────────────────────
# CONTACT ROUTE
# ─────────────────────────────────────────────
@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name    = request.form.get('name')
        email   = request.form.get('email')
        message = request.form.get('message')
        if contacts_col is not None:
            contacts_col.insert_one({"name": name, "email": email, "message": message, "timestamp": datetime.datetime.now()})
            flash("Message sent successfully!", "success")
            return redirect(url_for('contact'))
    return render_template('contact.html')


# ─────────────────────────────────────────────
# USER HISTORY DASHBOARD
# ─────────────────────────────────────────────
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash("Please login to view your dashboard.", "warning")
        return redirect(url_for('login'))
    user_history = list(recommendations_col.find({"user_id": session['user_id']}).sort("timestamp", -1))
    return render_template('dashboard.html', history=user_history)


# ─────────────────────────────────────────────
# FARMER REGISTRATION MODULE
# ─────────────────────────────────────────────
@app.route('/farmer/register', methods=['GET', 'POST'])
def register_farmer():
    if request.method == 'POST':
        crop_name  = request.form.get('crop')
        duration   = int(request.form.get('duration', CROP_DURATIONS.get(crop_name, 120)))
        start_date_str = request.form.get('start_date')

        try:
            start_date = datetime.datetime.strptime(start_date_str, '%Y-%m-%d')
        except:
            start_date = datetime.datetime.now()

        farmer_data = {
            "name":          request.form.get('name'),
            "village":       request.form.get('village'),
            "contact":       request.form.get('contact'),
            "farm_type":     request.form.get('farm_type'),
            "acres":         float(request.form.get('acres', 1)),
            "crop":          crop_name,
            "duration":      duration,
            "seed_quantity": request.form.get('seed_quantity'),
            "start_date":    start_date,
            "user_id":       session.get('user_id'),
            "created_at":    datetime.datetime.now(),
            "updated_at":    datetime.datetime.now(),
        }

        if farmers_col is not None:
            result = farmers_col.insert_one(farmer_data)
            flash("Farm registered successfully!", "success")
            return redirect(url_for('farmer_dashboard', farmer_id=str(result.inserted_id)))
        else:
            flash("Database unavailable. Please try again.", "danger")
            return redirect(url_for('register_farmer'))

    return render_template('register_farmer.html', crop_durations=CROP_DURATIONS)


@app.route('/farmer/dashboard/<farmer_id>')
def farmer_dashboard(farmer_id):
    try:
        farmer = farmers_col.find_one({"_id": ObjectId(farmer_id)})
    except:
        flash("Farmer not found.", "danger")
        return redirect(url_for('marketplace'))

    if not farmer:
        flash("Farmer not found.", "danger")
        return redirect(url_for('marketplace'))

    alert_data = get_crop_alerts(farmer['crop'], farmer['start_date'])
    return render_template('farmer_dashboard.html', farmer=farmer, alert=alert_data)


@app.route('/farmer/update/<farmer_id>', methods=['GET', 'POST'])
def update_farmer(farmer_id):
    try:
        farmer = farmers_col.find_one({"_id": ObjectId(farmer_id)})
    except:
        flash("Farmer not found.", "danger")
        return redirect(url_for('marketplace'))

    if request.method == 'POST':
        crop_name  = request.form.get('crop')
        duration   = int(request.form.get('duration', CROP_DURATIONS.get(crop_name, 120)))
        start_date_str = request.form.get('start_date')
        try:
            start_date = datetime.datetime.strptime(start_date_str, '%Y-%m-%d')
        except:
            start_date = farmer['start_date']

        update_data = {
            "name":          request.form.get('name'),
            "village":       request.form.get('village'),
            "contact":       request.form.get('contact'),
            "farm_type":     request.form.get('farm_type'),
            "acres":         float(request.form.get('acres', 1)),
            "crop":          crop_name,
            "duration":      duration,
            "seed_quantity": request.form.get('seed_quantity'),
            "start_date":    start_date,
            "updated_at":    datetime.datetime.now(),
        }
        farmers_col.update_one({"_id": ObjectId(farmer_id)}, {"$set": update_data})
        flash("Farm details updated successfully!", "success")
        return redirect(url_for('farmer_dashboard', farmer_id=farmer_id))

    return render_template('register_farmer.html', farmer=farmer, crop_durations=CROP_DURATIONS, edit_mode=True)


# ─────────────────────────────────────────────
# PUBLIC MARKETPLACE
# ─────────────────────────────────────────────
@app.route('/marketplace')
def marketplace():
    crop_filter = request.args.get('crop', '')
    query = {}
    if crop_filter:
        query['crop'] = crop_filter
    all_farmers = list(farmers_col.find(query).sort("created_at", -1)) if farmers_col is not None else []

    # Add expected yield to each farmer
    for f in all_farmers:
        f['_id'] = str(f['_id'])
        crop_info = next((c for c in [
            {"name": "Rice", "yield": "2.5-4.0"}, {"name": "Wheat", "yield": "3.0-5.0"},
            {"name": "Maize", "yield": "2.0-3.5"}, {"name": "Cotton", "yield": "1.5-2.5"},
            {"name": "Sugarcane", "yield": "60-80"}, {"name": "Potato", "yield": "15-25"},
            {"name": "Tomato", "yield": "10-15"}
        ] if c['name'] == f.get('crop')), None)
        f['expected_yield'] = crop_info['yield'] if crop_info else 'N/A'

    return render_template('marketplace.html', farmers=all_farmers, crop_filter=crop_filter,
                           crop_list=list(CROP_DURATIONS.keys()))


if __name__ == '__main__':
    app.run(debug=True)
