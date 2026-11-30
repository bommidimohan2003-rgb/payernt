"""
Payent — Quick Test Delivery Partner Account Generator
Creates an active, KYC-approved delivery partner account in the database (or mock memory)
with known credentials for immediate testing on the Android mobile app.
"""

import sys
import os
from datetime import datetime, timezone

# Ensure backend root is on sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from auth import hash_password
from delivery_database import (
    create_delivery_partner,
    create_or_update_partner_credentials,
    update_partner_kyc,
    update_delivery_partner,
    get_delivery_partner_by_id,
    get_delivery_partner_by_phone,
    get_delivery_partner_by_email,
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
    MOCK_DELIVERY_PARTNER_KYC,
)

def create_or_seed_partner(
    partner_id: str = "DP-TEST-001",
    name: str = "Test Delivery Partner",
    email: str = "rider.test@payent.com",
    phone: str = "+919876543210",
    password: str = "Partner@123",
    vehicle_type: str = "MOTORCYCLE"
):
    print("=" * 60)
    print(" PAYENT: CREATING TEST DELIVERY PARTNER ACCOUNT")
    print("=" * 60)

    # 1. Check existing partner
    existing = get_delivery_partner_by_id(partner_id)
    if not existing:
        # Check by email or phone
        existing = get_delivery_partner_by_email(email) or get_delivery_partner_by_phone(phone)

    if existing:
        target_id = existing["id"]
        print(f"[*] Found existing delivery partner: {target_id}")
    else:
        target_id = partner_id
        print(f"[*] Creating new delivery partner with ID: {target_id}...")
        create_delivery_partner({
            "id": target_id,
            "name": name,
            "email": email,
            "phone": phone,
            "vehicle_type": vehicle_type,
            "vehicle_registration_number": "KA01AB1234",
            "status": "ACTIVE"
        })

    # 2. Update status and availability to ACTIVE & ONLINE
    update_delivery_partner(target_id, {
        "status": "ACTIVE",
        "is_online": True,
        "is_busy": False,
        "vehicle_type": vehicle_type,
    })

    # 3. Approve KYC
    now_iso = datetime.now(timezone.utc).isoformat()
    update_partner_kyc(target_id, {
        "status": "APPROVED",
        "reviewed_at": now_iso,
        "reviewed_by": "admin@payent.com",
    })

    # 4. Set Password
    pw_hash = hash_password(password)
    create_or_update_partner_credentials(
        partner_id=target_id,
        password_hash=pw_hash,
        must_change_password=False,
    )

    print("\n[SUCCESS] Delivery partner account is ready to use!")
    print("-" * 60)
    print(f"  Partner ID  : {target_id}")
    print(f"  Email       : {email}")
    print(f"  Phone       : {phone}")
    print(f"  Password    : {password}")
    print(f"  Status      : ACTIVE")
    print(f"  KYC Status  : APPROVED")
    print(f"  Online      : YES (Ready for Dispatch)")
    print("-" * 60)
    print("\nYou can now open the Android Delivery App and log in using:")
    print(f"  Partner ID or Email : {target_id} (or {email})")
    print(f"  Password            : {password}\n")

if __name__ == "__main__":
    create_or_seed_partner()
