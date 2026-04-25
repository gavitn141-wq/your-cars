import os

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-this-secret-key")
    DATABASE = os.path.join(os.path.dirname(__file__), "rent_car.db")
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "static", "uploads")
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    IMAGE_UPLOAD_SIZE = (800, 500)
    PROFILE_IMAGE_SIZE = (300, 300)
    PERMANENT_SESSION_LIFETIME_SECONDS = 86400
    ADMIN_EMAIL = "admin@gmail.com"
    ADMIN_PASSWORD = "admin@123"
    USD_TO_INR = 83.0
    # Payment Configuration
    UPI_ID = "ganvitnitin886@okaxis"
    QR_CODE_IMAGE = "/paymant/image.png"  # Path to your QR code image
