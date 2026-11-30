# PAYENT DELIVERY PARTNER — PHASE 3B
# REST API CONTRACT SPECIFICATION

**Document Version:** 1.1.0  
**Phase:** 3B API Implementation & Mobile Alignment  
**Base URL:** Server Root (e.g., `https://payernt-production.up.railway.app` in Production / `http://10.0.2.2:8000` in Emulator Debug)  
**Security:** Bearer JWT Authentication (`Authorization: Bearer <token>`)

---

## 1. PARTNER AUTHENTICATION & KYC APIS (`/api/delivery-partner/*`)

### 1.1 Partner Registration
`POST /api/delivery-partner/register`
- **Auth:** Public
- **Request Body:**
  ```json
  {
    "name": "Rohan Kumar",
    "email": "rohan.delivery@example.com",
    "phone": "+919876543210",
    "vehicle_type": "MOTORCYCLE",
    "vehicle_registration_number": "KA01AB1234"
  }
  ```
- **Response `201 Created`:**
  ```json
  {
    "success": true,
    "message": "Delivery partner registered successfully. Please submit your KYC documents.",
    "data": {
      "partner_id": "DEL-A1B2C3D4",
      "name": "Rohan Kumar",
      "email": "rohan.delivery@example.com",
      "phone": "+919876543210",
      "vehicle_type": "MOTORCYCLE",
      "status": "REGISTERED",
      "kyc_status": "NOT_STARTED",
      "created_at": "2026-11-29T08:00:00Z"
    }
  }
  ```

### 1.2 Partner Login
`POST /api/delivery-partner/auth/login`
- **Auth:** Public
- **Request Body:**
  ```json
  {
    "partner_id": "DEL-A1B2C3D4",
    "password": "SecurePassword123!"
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "data": {
      "token": "<jwt_access_token>",
      "refresh_token": "<jwt_refresh_token>",
      "partner": {
        "id": "DEL-A1B2C3D4",
        "name": "Rohan Kumar",
        "email": "rohan.delivery@example.com",
        "phone": "+919876543210",
        "status": "ACTIVE",
        "is_online": false,
        "is_busy": false
      }
    }
  }
  ```

### 1.3 Setup Initial Password (Post-KYC Approval)
`POST /api/delivery-partner/auth/setup-password`
- **Auth:** Public (Single-use `setup_token` issued after admin KYC approval)
- **Request Body:**
  ```json
  {
    "setup_token": "<single_use_setup_token_from_admin_approval>",
    "new_password": "NewSecurePassword123!"
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "message": "Password configured successfully. You may now log in with your Partner ID.",
    "data": {
      "partner_id": "DEL-A1B2C3D4",
      "status": "ACTIVE"
    }
  }
  ```

### 1.4 Token Refresh
`POST /api/delivery-partner/auth/refresh`
- **Auth:** Public
- **Request Body:** `{"refresh_token": "<jwt_refresh_token>"}`
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "data": {
      "token": "<new_jwt_access_token>",
      "refresh_token": "<new_rotated_refresh_token>"
    }
  }
  ```

### 1.5 Logout
`POST /api/delivery-partner/auth/logout`
- **Auth:** `Authorization: Bearer <delivery_partner_jwt>` (Optional)
- **Response `200 OK`:** `{"success": true, "message": "Logged out successfully."}`

### 1.6 Forgot Password
`POST /api/delivery-partner/auth/forgot-password`
- **Auth:** Public
- **Request Body:** `{"identifier": "DEL-A1B2C3D4"}`
- **Response `200 OK`:** `{"success": true, "message": "If this account exists, password recovery instructions have been sent."}`

### 1.7 Reset Password
`POST /api/delivery-partner/auth/reset-password`
- **Auth:** Public
- **Request Body:** `{"reset_token": "<recovery_token>", "new_password": "NewPassword123!"}`
- **Response `200 OK`:** `{"success": true, "message": "Password configured successfully."}`

### 1.8 Profile & Operational State
`GET /api/delivery-partner/profile`
- **Auth:** `Authorization: Bearer <delivery_partner_jwt>`
- **Response `200 OK`:** Returns partner profile, `status`, `kyc_status`, `is_online`, `is_busy`, and `rating`.

### 1.9 KYC Document Upload
`POST /api/delivery-partner/kyc/documents`
- **Auth:** `Authorization: Bearer <delivery_partner_jwt>`
- **Content-Type:** `multipart/form-data`
- **Form Fields:** `document_type` (`DRIVING_LICENSE`, `AADHAAR_FRONT`, `AADHAAR_BACK`, `BANK_PROOF`), `file` (binary image/pdf)
- **Response `200 OK`:** Returns uploaded document ID and verification status.

### 1.10 KYC Submit for Review
`POST /api/delivery-partner/kyc`
- **Auth:** `Authorization: Bearer <delivery_partner_jwt>`
- **Request Body:**
  ```json
  {
    "driving_license_number": "KA0120220001234",
    "aadhaar_number": "123456789012",
    "bank_account_number": "987654321098",
    "bank_ifsc_code": "HDFC0001234",
    "bank_account_holder_name": "Rohan Kumar",
    "pan_number": "ABCDE1234F"
  }
  ```
- **Response `200 OK`:** Application enters `UNDER_REVIEW`.

### 1.11 KYC Status
`GET /api/delivery-partner/kyc/status`
- **Auth:** `Authorization: Bearer <delivery_partner_jwt>`
- **Response `200 OK`:** Returns current KYC status (`NOT_STARTED`, `INCOMPLETE`, `UNDER_REVIEW`, `APPROVED`, `REJECTED`) and document list.

---

## 2. DISPATCH & DELIVERY LIFECYCLE APIS (`/api/delivery-partner/*`)

### 2.1 Update Availability Status (Online / Offline Toggle)
`POST /api/delivery-partner/status`

- **Description:** Toggles the delivery partner's online availability status.
  - **Online restriction:** Partner must be operational and eligible (`status == 'ACTIVE'`, KYC `APPROVED`, password configured). Ineligible partners receive `403 Forbidden`.
  - **Offline restriction:** Partner cannot go offline while holding an active assigned delivery (`is_busy == 1`). Attempting to go offline while busy returns `400 Bad Request`.
- **Headers:** `Authorization: Bearer <delivery_partner_jwt>`
- **Request Body:**
  ```json
  {
    "isOnline": true
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "isOnline": true,
    "isBusy": false
  }
  ```
- **Response `400 Bad Request`:**
  ```json
  {
    "detail": "Cannot go offline while holding an active delivery."
  }
  ```
- **Response `403 Forbidden`:**
  ```json
  {
    "detail": "Cannot go online: Partner KYC verification is pending administrative approval."
  }
  ```

---

### 2.2 Available Broadcast Assignments
`GET /api/delivery-partner/assignments/available`

- **Description:** Returns active, unexpired broadcast offers emitted to the requesting partner.
- **Polling interval:** Clients should poll every 5 seconds while `isOnline == true`.
- **Headers:** `Authorization: Bearer <delivery_partner_jwt>`
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "isEligible": true,
    "count": 1,
    "availableAssignments": [
      {
        "assignmentId": "ASN-7b92f01a89c2",
        "deliveryId": "del-8f12a34b",
        "bookingId": "ORD-2026-1044",
        "deliveryType": "OUTBOUND",
        "pickupGeneralArea": "Indiranagar",
        "dropGeneralArea": "Koramangala",
        "expiresAt": "2026-11-29T08:55:00.000Z",
        "secondsRemaining": 48
      }
    ]
  }
  ```
- **Privacy Notice:** Exact street addresses and personal phone numbers are masked. Only general neighborhood/city areas are visible.

---

### 2.3 Accept Assignment (Atomic Claim)
`POST /api/delivery-partner/assignments/{id}/accept`

- **Description:** Executes atomic conditional claim transaction. First valid claim wins; competing concurrent attempts return 409 Conflict.
- **Headers:**
  - `Authorization: Bearer <delivery_partner_jwt>`
  - `Idempotency-Key: <fresh-uuid-string>` *(Mandatory; reuse same UUID on network retry)*
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "message": "Assignment successfully accepted.",
    "assignmentId": "ASN-7b92f01a89c2",
    "deliveryId": "del-8f12a34b",
    "status": "ASSIGNED",
    "assignedAt": "2026-11-29T08:54:15.000Z"
  }
  ```
- **Response `409 Conflict`:**
  ```json
  {
    "detail": "ASSIGNMENT_ALREADY_CLAIMED_OR_EXPIRED"
  }
  ```
  *(Mobile app must handle 409 gracefully: display inform banner and refresh available assignments).*

---

### 2.4 Reject Assignment
`POST /api/delivery-partner/assignments/{id}/reject`

- **Description:** Explicit manual rejection of an offer. Increments consecutive rejection counter; triggers a 15-minute cooldown on the 3rd consecutive rejection.
- **Headers:** `Authorization: Bearer <delivery_partner_jwt>`
- **Request Body:**
  ```json
  {
    "rejectionReason": "Distance too far from current location"
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "message": "Offer rejected.",
    "consecutiveRejections": 2,
    "inCooldown": false,
    "cooldownUntil": null
  }
  ```

---

### 2.5 Active Delivery
`GET /api/delivery-partner/deliveries/active`

- **Description:** Returns the partner's currently active delivery job with dynamic next steps.
- **Headers:** `Authorization: Bearer <delivery_partner_jwt>`
- **Response `200 OK` (Pre-Pickup — Status: `ASSIGNED` or `LENDER_REACHED`):**
  ```json
  {
    "success": true,
    "hasActiveDelivery": true,
    "delivery": {
      "deliveryId": "del-8f12a34b",
      "bookingId": "ORD-2026-1044",
      "deliveryType": "OUTBOUND",
      "status": "ASSIGNED",
      "pickup": {
        "address": "Apex Cinema Rentals, 100ft Road, Indiranagar, Bengaluru",
        "contactPhone": "+919876543210",
        "latitude": 12.9783,
        "longitude": 77.6408
      },
      "drop": {
        "address": "Address masked until equipment pickup verification",
        "contactPhone": "Phone masked until pickup",
        "fullAddressMasked": true,
        "latitude": 12.9352,
        "longitude": 77.6245
      },
      "nextValidStep": "LENDER_REACHED",
      "allowedNextSteps": ["LENDER_REACHED", "PICKUP_FAILED", "CANCELLED"],
      "updatedAt": "2026-11-29T08:54:15.000Z"
    }
  }
  ```
- **Response `200 OK` (Post-Pickup — Status: `ITEM_VERIFIED`, `OUT_FOR_DELIVERY`, etc. — Unmasked):**
  ```json
  {
    "success": true,
    "hasActiveDelivery": true,
    "delivery": {
      "deliveryId": "del-8f12a34b",
      "status": "ITEM_VERIFIED",
      "drop": {
        "address": "Flat 402, Coral Woods, HSR Layout, Bengaluru",
        "contactPhone": "+919876500000",
        "fullAddressMasked": false,
        "latitude": 12.9352,
        "longitude": 77.6245
      },
      "nextValidStep": "OUT_FOR_DELIVERY",
      "allowedNextSteps": ["OUT_FOR_DELIVERY", "DELIVERY_FAILED", "CANCELLED"]
    }
  }
  ```

---

### 2.6 Delivery Step Progression
`POST /api/delivery-partner/deliveries/{id}/step`

- **Description:** Progresses physical delivery status along the verified state machine.
- **Headers:**
  - `Authorization: Bearer <delivery_partner_jwt>`
  - `Idempotency-Key: <fresh-uuid-string>` *(Mandatory)*
- **Request Body:**
  ```json
  {
    "stepAction": "LENDER_REACHED",
    "notes": "Arrived at lender facility gate",
    "latitude": 12.9782,
    "longitude": 77.6409
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "deliveryId": "del-8f12a34b",
    "previousStatus": "ASSIGNED",
    "newStatus": "LENDER_REACHED",
    "isTerminal": false,
    "updatedAt": "2026-11-29T08:56:30.000Z"
  }
  ```

#### State Machine & Step Name Rules:
- **Outbound Transitions:**  
  `ASSIGNED` $\rightarrow$ `LENDER_REACHED` $\rightarrow$ `ITEM_VERIFIED` $\rightarrow$ `OUT_FOR_DELIVERY` $\rightarrow$ `CUSTOMER_REACHED` $\rightarrow$ `DELIVERED`  
  *(Failure/exception branches: `PICKUP_FAILED`, `DELIVERY_FAILED`, `CANCELLED`)*
- **Return Transitions:**  
  `RETURN_ASSIGNED` $\rightarrow$ `RETURN_PICKUP_REACHED` $\rightarrow$ `RETURN_ITEM_VERIFIED` $\rightarrow$ `RETURN_IN_TRANSIT` $\rightarrow$ `RETURN_LENDER_REACHED` $\rightarrow$ `RETURN_COMPLETED`  
  *(Failure/exception branches: `RETURN_PICKUP_FAILED`, `RETURN_FAILED`)*
- **Address Unmasking Rule:** Customer drop address and phone remain strictly masked in pre-pickup states (`ASSIGNED`, `LENDER_REACHED`). At step **`ITEM_VERIFIED`**, customer drop contact and exact street address are unlocked and unmasked.

---

### 2.7 Delivery History (Paginated)
`GET /api/delivery-partner/deliveries/history?limit=20&offset=0`

- **Description:** Returns paginated terminal deliveries (`DELIVERED`, `CANCELLED`, `RETURN_COMPLETED`, `PICKUP_FAILED`, `DELIVERY_FAILED`) completed by the authenticated partner only.
- **Headers:** `Authorization: Bearer <delivery_partner_jwt>`
- **Query Parameters:**
  - `limit`: Integer (default 20, range 1–100)
  - `offset`: Integer (default 0)
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "total": 42,
    "limit": 20,
    "offset": 0,
    "deliveries": [
      {
        "deliveryId": "del-8f12a34b",
        "bookingId": "ORD-2026-1044",
        "deliveryType": "OUTBOUND",
        "status": "DELIVERED",
        "pickup": {
          "address": "Indiranagar",
          "contactPhone": "******4321"
        },
        "drop": {
          "address": "Koramangala",
          "contactPhone": "******0000"
        },
        "completedAt": "2026-11-28T14:30:00.000Z",
        "createdAt": "2026-11-28T08:54:15.000Z"
      }
    ]
  }
  ```
- **Privacy Notice:** Customer and vendor phone numbers are masked (`******XXXX`), and addresses display general area only to comply with data privacy policies.

---

## 3. WEBSOCKET REAL-TIME CONTRACT

`GET /api/deliveries/{delivery_id}/ws?token=<jwt_token>`

- **Authentication:** Query parameter `token` with partner JWT carrying `account_type == "delivery_partner"`.
- **Authorization:** Permitted if token partner ID matches `delivery.delivery_boy_id`.
- **Events Emitted:**
  - `delivery.connected` — Initial handshake.
  - `delivery.status_changed` — Step progression broadcast.

---

## 4. PARTNER ISSUES, FAQS & EARNINGS APIS (`/api/delivery-partner/*`)

### 4.1 Create Support Issue
`POST /api/delivery-partner/issues`
- **Auth:** Partner JWT (`get_current_delivery_partner`)
- **Rate Limit:** 5 issues per hour per partner
- **Request Body:**
  ```json
  {
    "category": "ORDERS",
    "priority": "MEDIUM",
    "subject": "Vendor handover delay",
    "description": "Vendor store is delayed releasing package ORD-2026-1044.",
    "deliveryId": "DEL-2026-1044"
  }
  ```
- **Validation:** `category` in `["ORDERS", "EARNINGS_PAYMENTS", "ACCOUNT", "KYC", "PICKUP", "DELIVERY", "OTHER"]`. If `deliveryId` provided, must belong to partner (BOLA enforcement).
- **Response `201 Created` / `200 OK`:** Returns created issue with first thread message.

### 4.2 List Partner Issues
`GET /api/delivery-partner/issues?limit=20&offset=0&status=OPEN`
- **Auth:** Partner JWT. Returns strictly authenticated partner's issues.

### 4.3 Issue Detail & Conversation
`GET /api/delivery-partner/issues/{id}`
- **Auth:** Partner JWT. Another partner's issue returns `404 Not Found`.

### 4.4 Reply to Issue
`POST /api/delivery-partner/issues/{id}/messages`
- **Auth:** Partner JWT.
- **Request Body:** `{"body": "Additional details provided."}`
- **Rules:** Rejects closed issues with `400 Bad Request`.

### 4.5 Published FAQs
`GET /api/delivery-partner/faqs?category=ORDERS&language=en`
- **Auth:** Optional / Partner authenticated.
- **Cache-Control:** `private, max-age=300`. Returns only `is_published = 1` items.

### 4.6 Partner Earnings Summary
`GET /api/delivery-partner/earnings/summary`
- **Auth:** Partner JWT. Strictly BOLA-enforced.
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "currency": "INR",
    "totalEarnedPaise": 45000,
    "total_earned_paise": 45000,
    "pendingPaise": 15000,
    "pending_paise": 15000,
    "approvedPaise": 20000,
    "approved_paise": 20000,
    "paidPaise": 25000,
    "paid_paise": 25000,
    "totalEarnings": 450.0,
    "todayEarnings": 0.0,
    "weeklyEarnings": 450.0,
    "monthlyEarnings": 450.0,
    "completedDeliveriesCount": 0,
    "nextPayoutDate": "Thursday",
    "payoutStatus": "PENDING"
  }
  ```

### 4.7 Partner Earnings History
`GET /api/delivery-partner/earnings?limit=20&offset=0&status=APPROVED`
- **Auth:** Partner JWT. Strictly BOLA-enforced.
- **Response `200 OK`:** Paginated earnings list with amounts in integer paise. Sensitive admin fields (`approved_by`, `settings_id`) are omitted.

---

## 5. ADMIN DELIVERY GROUP ENDPOINTS (`/api/admin/delivery/*` & `/api/admin/delivery-partners/*`)

Every admin endpoint requires `get_current_admin_user` with valid admin role (`admin` or `superadmin`). Customer and partner tokens are rejected with `403 Forbidden`. Money-changing and destructive actions require `superadmin`.

### 5.1 Dispatch Queue (`/api/admin/delivery/dispatch-queue`)
- `GET /api/admin/delivery/dispatch-queue`: Real-time queue of UNASSIGNED, OFFERED, STUCK, and IN_PROGRESS deliveries. Returns `{ "queue": [...], "count": N, "summary": {...} }`.
- `POST /api/admin/delivery/dispatch-queue/{delivery_id}/direct-assign`: Superadmin/Admin direct assignment to partner.
- `POST /api/admin/delivery/dispatch-queue/{delivery_id}/reassign`: Reassigns in-progress delivery to a new partner.
- `POST /api/admin/delivery/dispatch-queue/{delivery_id}/cancel`: Cancels delivery job.

### 5.2 KYC Review (`/api/admin/delivery/kyc` & `/api/admin/delivery-partners/{id}/kyc`)
- `GET /api/admin/delivery/kyc`: Server-side paginated list of partners with status filter (e.g. `KYC_PENDING`, `APPROVED`, `REJECTED`).
- `GET /api/admin/delivery/kyc/{partner_id}`: Partner profile, document list, audit trail, and masked identifiers.
- `POST /api/admin/delivery-partners/{partner_id}/kyc/approve`: Superadmin/Admin approval. Transitions partner to `APPROVED` / `ACTIVE`.
- `POST /api/admin/delivery-partners/{partner_id}/kyc/reject`: Rejection with preset reason code and mandatory notes.
- `GET /api/admin/delivery-partners/{partner_id}/documents/{doc_id}`: Stream document bytes with `nosniff` and `no-store`.

### 5.3 Earnings & Settings (`/api/admin/delivery/earnings/*`)
- `GET /api/admin/delivery/earnings`: Paginated earnings list with partner details (soft-deleted partners joined as "Deleted Partner").
- `GET /api/admin/delivery/earnings/summary`: Aggregated totals across all statuses (all integer paise).
- `GET /api/admin/delivery/earnings/settings`: Current active payout settings and version history.
- `PUT /api/admin/delivery/earnings/settings`: Superadmin only. Inserts new active settings row and deactivates prior in one transaction.
- `POST /api/admin/delivery/earnings/accrue`: Idempotent batch accrual for eligible completed deliveries (`INSERT IGNORE`).
- `POST /api/admin/delivery/earnings/approve`: Approve pending earnings. Respects `REQUIRE_SECOND_ADMIN_FOR_PAYOUT` (case-insensitive check).
- `POST /api/admin/delivery/earnings/payout`: Superadmin mark approved earnings as PAID with transaction reference.

### 5.4 Frequently Asked Questions (`/api/admin/delivery/faqs`)
- `GET /api/admin/delivery/faqs`: List all FAQs (published and drafts).
- `POST /api/admin/delivery/faqs`: Create FAQ item.
- `PUT /api/admin/delivery/faqs/{id}`: Update FAQ question, answer, status, or category.
- `DELETE /api/admin/delivery/faqs/{id}`: Delete FAQ item.
- `PUT /api/admin/delivery/faqs/reorder`: Atomic batch reorder within category.

### 5.5 Agent Issues Desk (`/api/admin/delivery/issues`)
- `GET /api/admin/delivery/issues`: Paginated partner support issues with category, priority, and status filters.
- `GET /api/admin/delivery/issues/{id}`: Issue thread, messages, and associated delivery details.
- `POST /api/admin/delivery/issues/{id}/reply`: Admin response message. Rejects CLOSED issues with 400.
- `PUT /api/admin/delivery/issues/{id}/status`: Transition issue status (`OPEN`, `IN_PROGRESS`, `CLOSED`).
- `PUT /api/admin/delivery/issues/{id}/assign`: Assign issue to an active admin account or unassign.

