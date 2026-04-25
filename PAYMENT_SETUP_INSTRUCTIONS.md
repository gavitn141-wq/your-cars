# Payment System Setup Instructions

## ✅ Completed Configuration

The payment verification system has been fully implemented with the following features:

### Features:
1. **QR Code & UPI Payment Display** - Users see the QR code and UPI ID on the payment page
2. **Payment Proof Upload** - Users can upload payment screenshots with UTR and transaction details
3. **Admin Verification** - Admin can approve or reject payments with remarks
4. **Payment Status Tracking** - Users see real-time payment verification status
5. **Database Support** - New payment_proofs table stores all payment verification records

---

## 🎯 IMPORTANT: Save Your QR Code Image

### Step 1: Save the QR Code
The QR code image you provided needs to be saved in the uploads folder:

**Save the attached QR code image as:** 
```
static/uploads/upi_qr.jpg
```

**Full Path:**
```
C:\Users\ganvi\OneDrive\Desktop\rent car\static\uploads\upi_qr.jpg
```

### Step 2: How to Save
1. Right-click on the QR code image (from the attachment)
2. Select "Save image as..."
3. Navigate to: `C:\Users\ganvi\OneDrive\Desktop\rent car\static\uploads\`
4. Name it: `upi_qr.jpg`
5. Click Save

### Step 3: Verify
Go to: http://localhost:5000 and try to make an online payment. You should see:
- The QR code displaying correctly
- UPI ID: **ganvitnitin886@okaxis**
- Payment amount displayed

---

## 📋 Payment Flow

### For Users:
1. User selects "Online Payment" when renting a car
2. User is redirected to payment confirmation page
3. Page displays:
   - QR code
   - UPI ID: `ganvitnitin886@okaxis`
   - Amount to pay
4. User makes payment via UPI
5. User uploads payment proof with:
   - Full name (as per payment)
   - UTR number
   - Payment screenshot
   - Optional notes
6. Status shows "⏳ Pending Verification"

### For Admin:
1. Admin logs in to Admin Dashboard
2. Sees "Pending Payment Verifications" section
3. Reviews payment proof image
4. Can:
   - **Approve**: Payment marked as "✓ Completed"
   - **Reject**: User must resubmit (with optional reason)
5. User gets notified via status update

---

## 🔄 Payment Statuses

| Status | Meaning | User Can Action |
|--------|---------|-----------------|
| **Pending** | Initial state before payment | Pay Now |
| **Pending Verification** | Proof uploaded, awaiting admin | View Status |
| **Completed** | ✓ Admin approved | None |
| **Failed** | ✗ Admin rejected | Pay Now (retry) |

---

## 🔑 Configuration

**UPI ID:** `ganvitnitin886@okaxis`
**QR Code Path:** `/static/uploads/upi_qr.jpg`

These are configured in `config.py`:
```python
UPI_ID = "ganvitnitin886@okaxis"
QR_CODE_IMAGE = "/static/uploads/upi_qr.jpg"
```

---

## 🧪 Testing

1. **As User:**
   - Select a car, choose "Online Payment"
   - Confirm rental
   - Should see payment page with QR code and UPI ID
   - Upload payment proof
   - Status changes to "Pending Verification"

2. **As Admin:**
   - Login to admin dashboard
   - See pending payments in a new section
   - Approve or reject payments
   - User sees status update

---

## 📝 Database Changes

New table `payment_proofs` created with:
- `rental_id` - Reference to rental
- `user_id` - Reference to user
- `from_name` - Name used for payment
- `utr` - Transaction reference
- `proof_image_url` - Screenshot path
- `notes` - Optional notes
- `status` - Pending/Approved/Rejected
- `admin_remarks` - Admin feedback
- `created_at` - Submission time
- `verified_at` - Verification time

---

## ✨ All Done!

Once you save the QR code image, the entire payment system is ready to use.

Need help? Check the endpoints:
- `/upload-payment-proof/<rental_id>` - User payment upload
- `/admin/verify-payment/<proof_id>/<action>` - Admin approval
- `/admin/dashboard` - Admin verification panel
