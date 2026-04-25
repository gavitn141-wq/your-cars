from datetime import datetime, timedelta
import os
import re
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config
from database import close_db, get_db, init_db, query_db

app = Flask(__name__)
app.config.from_object(Config)
app.permanent_session_lifetime = timedelta(seconds=Config.PERMANENT_SESSION_LIFETIME_SECONDS)
app.teardown_appcontext(close_db)

with app.app_context():
    init_db()

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ONLINE_PAYMENT_METHODS = {"upi"}
PAYMENT_OPTIONS = [
    ("cash", "Cash on Pickup"),
    ("upi", "Pay by UPI"),
]


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_IMAGE_EXTENSIONS


def process_image(image_path, size):
    with Image.open(image_path) as image:
        image = image.convert("RGB")
        target_ratio = size[0] / size[1]
        src_ratio = image.width / image.height
        if src_ratio > target_ratio:
            new_width = int(target_ratio * image.height)
            left = (image.width - new_width) // 2
            image = image.crop((left, 0, left + new_width, image.height))
        else:
            new_height = int(image.width / target_ratio)
            top = (image.height - new_height) // 2
            image = image.crop((0, top, image.width, top + new_height))
        image = image.resize(size, Image.LANCZOS)
        image.save(image_path, format="JPEG", quality=85)


def payment_label(payment_method):
    labels = {
        "cash": "Cash on Pickup",
        "upi": "UPI",
        "card": "Card",
        "netbanking": "Net Banking",
        "online": "Online",
    }
    return labels.get(payment_method, payment_method.replace("_", " ").title())


def record_payment(conn, rental_id, amount, method, status, paid_at):
    conn.execute(
        "INSERT INTO payments (rental_id, amount, method, status, paid_at) VALUES (?, ?, ?, ?, ?)",
        (rental_id, amount, method, status, paid_at),
    )


Path(Config.UPLOAD_FOLDER).mkdir(parents=True, exist_ok=True)


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to access this page.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("is_admin"):
            flash("Admin access is required.", "error")
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped_view


@app.before_request
def make_session_permanent():
    if session:
        session.permanent = True


@app.route("/paymant/<filename>")
def serve_paymant(filename):
    """Serve files from the paymant folder (e.g., QR code image)"""
    paymant_path = os.path.join(os.path.dirname(__file__), "paymant", filename)
    if os.path.exists(paymant_path):
        return send_file(paymant_path)
    flash("File not found.", "error")
    return redirect(url_for("index"))


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.", "error")
            return redirect(url_for("register"))
        if not EMAIL_PATTERN.match(email):
            flash("Please enter a valid email address.", "error")
            return redirect(url_for("register"))
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return redirect(url_for("register"))

        existing_user = query_db("SELECT id FROM users WHERE email = ?", (email,), one=True)
        if existing_user:
            flash("This email is already registered.", "error")
            return redirect(url_for("register"))

        password_hash = generate_password_hash(password)
        conn = get_db()
        conn.execute(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (name, email, password_hash, datetime.utcnow().isoformat()),
        )
        conn.commit()
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please provide both email and password.", "error")
            return redirect(url_for("login"))

        user = query_db("SELECT * FROM users WHERE email = ?", (email,), one=True)
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["is_admin"] = bool(user["is_admin"])
            flash("Login successful.", "success")
            return redirect(url_for("admin_dashboard" if user["is_admin"] else "user_dashboard"))

        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query_db("SELECT * FROM users WHERE email = ? AND is_admin = 1", (email,), one=True)

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["is_admin"] = True
            flash("Admin login successful.", "success")
            return redirect(url_for("admin_dashboard"))

        flash("Invalid admin credentials.", "error")
    return render_template("admin_login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    cars = query_db("SELECT * FROM cars ORDER BY created_at DESC")
    
    # Get pending booking requests
    pending_bookings = query_db(
        "SELECT rentals.*, users.name as user_name, users.email, cars.name as car_name "
        "FROM rentals "
        "JOIN users ON rentals.user_id = users.id "
        "JOIN cars ON rentals.car_id = cars.id "
        "WHERE rentals.status = 'Pending Approval' "
        "ORDER BY rentals.rented_at DESC"
    )
    
    # Get pending UPI payment verifications
    pending_payments = query_db(
        "SELECT payment_proofs.*, rentals.total_price, rentals.user_id, rentals.payment_method, cars.name as car_name "
        "FROM payment_proofs "
        "JOIN rentals ON payment_proofs.rental_id = rentals.id "
        "JOIN cars ON rentals.car_id = cars.id "
        "WHERE payment_proofs.status = 'Pending' "
        "ORDER BY payment_proofs.created_at DESC"
    )
    
    return render_template(
        "admin_dashboard.html",
        cars=cars,
        pending_bookings=pending_bookings,
        pending_payments=pending_payments,
        usd_to_inr=Config.USD_TO_INR
    )


@app.route("/admin/add-car", methods=["POST"])
@admin_required
def add_car():
    name = request.form.get("name", "").strip()
    info = request.form.get("info", "").strip()
    price_per_day = request.form.get("price_per_day", "").strip()
    image_file = request.files.get("image_file")

    if not all([name, info, price_per_day]):
        flash("All fields are required.", "error")
        return redirect(url_for("admin_dashboard"))

    if image_file is None or image_file.filename == "":
        flash("Please upload an image file.", "error")
        return redirect(url_for("admin_dashboard"))

    if not allowed_file(image_file.filename):
        flash("Only PNG, JPG, JPEG, and WEBP images are allowed.", "error")
        return redirect(url_for("admin_dashboard"))

    try:
        price = float(price_per_day)
        if price <= 0:
            raise ValueError()
    except ValueError:
        flash("Price must be a positive number.", "error")
        return redirect(url_for("admin_dashboard"))

    filename = secure_filename(image_file.filename)
    filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{filename}"
    upload_path = Path(Config.UPLOAD_FOLDER) / filename
    image_file.save(upload_path)
    process_image(upload_path, Config.IMAGE_UPLOAD_SIZE)

    image_url = f"/static/uploads/{filename}"
    conn = get_db()
    conn.execute(
        "INSERT INTO cars (name, info, image_url, price_per_day, created_at) VALUES (?, ?, ?, ?, ?)",
        (name, info, image_url, price, datetime.utcnow().isoformat()),
    )
    conn.commit()
    flash("Car added successfully.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/delete-car/<int:car_id>", methods=["POST"])
@admin_required
def delete_car(car_id):
    conn = get_db()
    conn.execute("DELETE FROM cars WHERE id = ?", (car_id,))
    conn.commit()
    flash("Car deleted successfully.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/approve-booking/<int:rental_id>", methods=["POST"])
@admin_required
def approve_booking(rental_id):
    conn = get_db()
    rental = conn.execute("SELECT * FROM rentals WHERE id = ?", (rental_id,)).fetchone()
    
    if not rental:
        flash("Booking not found.", "error")
        return redirect(url_for("admin_dashboard"))
    
    # Update rental status to Confirmed
    conn.execute(
        "UPDATE rentals SET status = ? WHERE id = ?",
        ("Confirmed", rental_id)
    )
    conn.commit()
    flash(f"Booking request #{rental_id} approved successfully.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/reject-booking/<int:rental_id>", methods=["POST"])
@admin_required
def reject_booking(rental_id):
    conn = get_db()
    rental = conn.execute("SELECT * FROM rentals WHERE id = ?", (rental_id,)).fetchone()
    
    if not rental:
        flash("Booking not found.", "error")
        return redirect(url_for("admin_dashboard"))
    
    # Update rental status to Rejected
    conn.execute(
        "UPDATE rentals SET status = ? WHERE id = ?",
        ("Rejected", rental_id)
    )
    conn.commit()
    flash(f"Booking request #{rental_id} rejected successfully.", "warning")
    return redirect(url_for("admin_dashboard"))


@app.route("/user/dashboard")
@login_required
def user_dashboard():
    cars = query_db("SELECT * FROM cars ORDER BY created_at DESC")
    user = query_db(
        "SELECT id, name, email, created_at, profile_image FROM users WHERE id = ?",
        (session["user_id"],),
        one=True,
    )
    rentals = query_db(
        "SELECT rentals.id, rentals.car_id, rentals.days, rentals.total_price, rentals.status, rentals.rented_at, "
        "rentals.payment_method, rentals.payment_status, rentals.paid_at, "
        "COALESCE(cars.name, 'Car removed') AS name, cars.image_url "
        "FROM rentals LEFT JOIN cars ON rentals.car_id = cars.id "
        "WHERE rentals.user_id = ? ORDER BY rentals.rented_at DESC",
        (session["user_id"],),
    )
    
    active_rentals = sum(1 for rental in rentals if rental["status"] == "Confirmed")
    paid_rentals = sum(1 for rental in rentals if rental["payment_status"] == "Paid")
    total_bookings = len(rentals)
    total_spent = sum(rental["total_price"] for rental in rentals)
    last_booking = rentals[0]["rented_at"][:10] if rentals else None
    return render_template(
        "user_dashboard.html",
        cars=cars,
        rentals=rentals,
        user=user,
        active_rentals=active_rentals,
        paid_rentals=paid_rentals,
        total_bookings=total_bookings,
        total_spent=total_spent,
        last_booking=last_booking,
        usd_to_inr=Config.USD_TO_INR,
        payment_label=payment_label,
    )


@app.route("/user/profile")
@login_required
def user_profile():
    user = query_db(
        "SELECT id, name, email, created_at, profile_image FROM users WHERE id = ?",
        (session["user_id"],),
        one=True,
    )
    rentals = query_db(
        "SELECT rentals.id, rentals.car_id, rentals.days, rentals.total_price, rentals.status, rentals.rented_at, "
        "rentals.payment_method, rentals.payment_status, rentals.paid_at, "
        "COALESCE(cars.name, 'Car removed') AS name "
        "FROM rentals LEFT JOIN cars ON rentals.car_id = cars.id "
        "WHERE rentals.user_id = ? ORDER BY rentals.rented_at DESC",
        (session["user_id"],),
    )
    total_bookings = len(rentals)
    active_rentals = sum(1 for rental in rentals if rental["status"] == "Confirmed")
    paid_rentals = sum(1 for rental in rentals if rental["payment_status"] == "Paid")
    return render_template(
        "user_profile.html",
        user=user,
        rentals=rentals,
        total_bookings=total_bookings,
        active_rentals=active_rentals,
        paid_rentals=paid_rentals,
        usd_to_inr=Config.USD_TO_INR,
        payment_label=payment_label,
    )


@app.route("/user/upload-profile-image", methods=["POST"])
@login_required
def upload_profile_image():
    if "profile_image" not in request.files:
        flash("No image file selected.", "error")
        return redirect(url_for("user_dashboard"))

    file = request.files["profile_image"]
    if file.filename == "":
        flash("No image file selected.", "error")
        return redirect(url_for("user_dashboard"))

    if not allowed_file(file.filename):
        flash("Invalid file type. Allowed types: JPG, PNG, GIF, WebP.", "error")
        return redirect(url_for("user_dashboard"))

    uploads_dir = Path(Config.UPLOAD_FOLDER)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    filename = secure_filename(file.filename)
    user_profile_dir = uploads_dir / "profiles"
    user_profile_dir.mkdir(parents=True, exist_ok=True)

    unique_filename = f"profile_{session['user_id']}_{datetime.utcnow().timestamp()}.jpg"
    filepath = user_profile_dir / unique_filename

    file.save(str(filepath))
    process_image(str(filepath), Config.PROFILE_IMAGE_SIZE)

    db = get_db()
    relative_path = f"uploads/profiles/{unique_filename}"
    db.execute(
        "UPDATE users SET profile_image = ? WHERE id = ?",
        (relative_path, session["user_id"]),
    )
    db.commit()

    flash("Profile image uploaded successfully!", "success")
    return redirect(url_for("user_dashboard"))


@app.route("/rent/<int:car_id>", methods=["GET", "POST"])
@login_required
def rent_car(car_id):
    car = query_db("SELECT * FROM cars WHERE id = ?", (car_id,), one=True)
    if car is None:
        flash("Car not found.", "error")
        return redirect(url_for("user_dashboard"))

    # Check if car is already booked (has Confirmed status)
    booked_rental = query_db(
        "SELECT id FROM rentals WHERE car_id = ? AND status = 'Confirmed'",
        (car_id,),
        one=True
    )
    if booked_rental:
        flash("This car is already booked. Please select another car.", "error")
        return redirect(url_for("user_dashboard"))

    if request.method == "POST":
        renter_name = request.form.get("renter_name", "").strip()
        phone_number = request.form.get("phone_number", "").strip()
        days = request.form.get("days", "").strip()
        
        if not renter_name:
            flash("Please enter your full name.", "error")
            return redirect(url_for("rent_car", car_id=car_id))
        
        if not phone_number:
            flash("Please enter your phone number.", "error")
            return redirect(url_for("rent_car", car_id=car_id))
        
        if not days.isdigit() or int(days) < 1:
            flash("Please enter a valid number of days.", "error")
            return redirect(url_for("rent_car", car_id=car_id))

        payment_method = request.form.get("payment_method", "").strip().lower()
        if not payment_method or payment_method not in {"cash", "upi"}:
            flash("Please choose a valid payment method.", "error")
            return redirect(url_for("rent_car", car_id=car_id))

        days_count = int(days)
        total_price = days_count * car["price_per_day"]
        rented_at = datetime.utcnow().isoformat()

        conn = get_db()
        
        if payment_method == "cash":
            # For cash payments, create rental with pending approval status
            cursor = conn.execute(
                "INSERT INTO rentals (user_id, car_id, days, total_price, status, rented_at, payment_method, payment_status, renter_name, phone_number) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session["user_id"],
                    car_id,
                    days_count,
                    total_price,
                    "Pending Approval",
                    rented_at,
                    payment_method,
                    "Pending",
                    renter_name,
                    phone_number,
                ),
            )
            rental_id = cursor.lastrowid
            conn.commit()
            flash(
                f"Booking request submitted. Admin will review and confirm. Total: ₹{total_price * Config.USD_TO_INR:.2f}",
                "success",
            )
            return redirect(url_for("user_dashboard"))
        
        elif payment_method == "upi":
            # For UPI payments, create rental with pending approval status
            cursor = conn.execute(
                "INSERT INTO rentals (user_id, car_id, days, total_price, status, rented_at, payment_method, payment_status, renter_name, phone_number) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session["user_id"],
                    car_id,
                    days_count,
                    total_price,
                    "Pending Approval",
                    rented_at,
                    payment_method,
                    "Pending",
                    renter_name,
                    phone_number,
                ),
            )
            rental_id = cursor.lastrowid
            conn.commit()
            # Redirect to UPI payment page
            return redirect(url_for("upi_payment", rental_id=rental_id))

    return render_template(
        "rent_confirmation.html",
        car=car,
        usd_to_inr=Config.USD_TO_INR,
        payment_options=PAYMENT_OPTIONS,
    )


@app.route("/upi-payment/<int:rental_id>", methods=["GET", "POST"])
@login_required
def upi_payment(rental_id):
    """UPI payment page with QR code and payment details form"""
    conn = get_db()
    rental = conn.execute("SELECT * FROM rentals WHERE id = ? AND user_id = ?", (rental_id, session["user_id"])).fetchone()
    
    if not rental:
        flash("Rental not found.", "error")
        return redirect(url_for("user_dashboard"))
    
    if rental["payment_method"] != "upi":
        flash("This rental is not for UPI payment.", "error")
        return redirect(url_for("user_dashboard"))
    
    if request.method == "POST":
        from_name = request.form.get("from_name", "").strip()
        utr = request.form.get("utr", "").strip()
        
        if not from_name or not utr:
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("upi_payment", rental_id=rental_id))
        
        # Insert payment proof
        conn.execute(
            "INSERT INTO payment_proofs (rental_id, user_id, from_name, utr, proof_image_url, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (rental_id, session["user_id"], from_name, utr, "", "Pending", datetime.utcnow().isoformat())
        )
        
        # Update rental payment status to Pending Verification
        conn.execute("UPDATE rentals SET payment_status = ? WHERE id = ?", ("Pending Verification", rental_id))
        conn.commit()
        
        flash("Payment details submitted. Waiting for admin approval.", "info")
        return redirect(url_for("user_dashboard"))
    
    car = conn.execute("SELECT * FROM cars WHERE id = ?", (rental["car_id"],)).fetchone()
    payment_proof = conn.execute(
        "SELECT * FROM payment_proofs WHERE rental_id = ? ORDER BY created_at DESC LIMIT 1",
        (rental_id,)
    ).fetchone()
    
    return render_template(
        "upi_payment.html",
        rental=rental,
        car=car,
        payment_proof=payment_proof,
        usd_to_inr=Config.USD_TO_INR,
        upi_id=Config.UPI_ID,
        qr_code=Config.QR_CODE_IMAGE
    )


@app.route("/admin/approve-upi-payment/<int:proof_id>", methods=["POST"])
@admin_required
def approve_upi_payment(proof_id):
    """Admin approves UPI payment"""
    conn = get_db()
    payment_proof = conn.execute("SELECT * FROM payment_proofs WHERE id = ?", (proof_id,)).fetchone()
    
    if not payment_proof:
        flash("Payment proof not found.", "error")
        return redirect(url_for("admin_dashboard"))
    
    remarks = request.form.get("remarks", "").strip()
    
    # Update proof status
    conn.execute(
        "UPDATE payment_proofs SET status = ?, verified_at = ?, admin_remarks = ? WHERE id = ?",
        ("Approved", datetime.utcnow().isoformat(), remarks, proof_id)
    )
    
    # Update rental payment status
    conn.execute(
        "UPDATE rentals SET payment_status = ? WHERE id = ?",
        ("Completed", payment_proof["rental_id"])
    )
    
    # Create payment record
    rental = conn.execute("SELECT total_price FROM rentals WHERE id = ?", (payment_proof["rental_id"],)).fetchone()
    record_payment(
        conn,
        payment_proof["rental_id"],
        rental["total_price"],
        "upi",
        "Completed",
        datetime.utcnow().isoformat()
    )
    
    conn.commit()
    flash(f"Payment approved for rental ID {payment_proof['rental_id']}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/reject-upi-payment/<int:proof_id>", methods=["POST"])
@admin_required
def reject_upi_payment(proof_id):
    """Admin rejects UPI payment"""
    conn = get_db()
    payment_proof = conn.execute("SELECT * FROM payment_proofs WHERE id = ?", (proof_id,)).fetchone()
    
    if not payment_proof:
        flash("Payment proof not found.", "error")
        return redirect(url_for("admin_dashboard"))
    
    remarks = request.form.get("remarks", "").strip()
    
    # Update proof status
    conn.execute(
        "UPDATE payment_proofs SET status = ?, verified_at = ?, admin_remarks = ? WHERE id = ?",
        ("Rejected", datetime.utcnow().isoformat(), remarks, proof_id)
    )
    
    # Update rental payment status to Failed
    conn.execute(
        "UPDATE rentals SET payment_status = ? WHERE id = ?",
        ("Failed", payment_proof["rental_id"])
    )
    
    conn.commit()
    flash(f"Payment rejected for rental ID {payment_proof['rental_id']}. User can resubmit.", "warning")
    return redirect(url_for("admin_dashboard"))


@app.route("/pay-rental/<int:rental_id>", methods=["POST"])
@login_required
def pay_rental(rental_id):
    conn = get_db()
    rental = conn.execute("SELECT * FROM rentals WHERE id = ? AND user_id = ?", (rental_id, session["user_id"])).fetchone()
    if not rental:
        flash("Rental not found.", "error")
        return redirect(url_for("user_dashboard"))
    
    if rental["payment_status"] != "Failed":
        flash("This rental payment is already processed.", "error")
        return redirect(url_for("user_dashboard"))
    
    # Redirect to UPI payment page to resubmit
    return redirect(url_for("upi_payment", rental_id=rental_id))


@app.route("/cancel-rental/<int:rental_id>", methods=["POST"])
@login_required
def cancel_rental(rental_id):
    conn = get_db()
    rental = conn.execute("SELECT * FROM rentals WHERE id = ? AND user_id = ?", (rental_id, session["user_id"])).fetchone()
    if rental is None:
        flash("Rental not found.", "error")
        return redirect(url_for("user_dashboard"))

    if rental["status"] == "Cancelled":
        flash("This rental is already cancelled.", "error")
        return redirect(url_for("user_dashboard"))

    payment_status = "Refunded" if rental["payment_status"] == "Paid" else rental["payment_status"]
    conn.execute(
        "UPDATE rentals SET status = ?, payment_status = ? WHERE id = ?",
        ("Cancelled", payment_status, rental_id),
    )
    conn.commit()
    flash("Rental cancelled successfully.", "success")
    return redirect(url_for("user_dashboard"))


@app.route("/remove-rental-history/<int:rental_id>", methods=["POST"])
@login_required
def remove_rental_history(rental_id):
    conn = get_db()
    rental = conn.execute("SELECT * FROM rentals WHERE id = ? AND user_id = ?", (rental_id, session["user_id"])).fetchone()
    
    if rental is None:
        flash("Rental not found.", "error")
        return redirect(url_for("user_dashboard"))
    
    if rental["status"] not in ("Cancelled", "Rejected"):
        flash("Only cancelled or rejected bookings can be removed from history.", "error")
        return redirect(url_for("user_dashboard"))
    
    # Delete the rental from history
    conn.execute("DELETE FROM rentals WHERE id = ?", (rental_id,))
    conn.commit()
    flash("Booking removed from your history.", "success")
    return redirect(url_for("user_dashboard"))


if __name__ == "__main__":
    app.run(host='0.0.0.0', debug=True)
