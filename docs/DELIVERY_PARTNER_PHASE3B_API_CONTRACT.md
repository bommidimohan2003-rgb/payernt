# PAYENT DELIVERY PARTNER — PHASE 3B
# REST API CONTRACT SPECIFICATION

**Document Version:** 1.0.0  
**Phase:** 3B API Implementation  
**Base URL:** `https://api.payent.in` (Production) / `http://localhost:8000` (Local)  
**Security:** Bearer JWT Authentication  

---

## 1. DELIVERY PARTNER APIS (`/api/delivery-partner/*`)

### 1.1 Available Broadcast Assignments
`GET /api/delivery-partner/assignments/available`

- **Description:** Returns active, unexpired broadcast offers emitted to the requesting partner.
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
        "expiresAt": "2026-11-28T08:55:00.000Z",
        "secondsRemaining": 48
      }
    ]
  }
  ```
- **Privacy Notice:** Exact street addresses and personal phone numbers are masked. Fabricated compensation/earnings fields are omitted.

---

### 1.2 Accept Assignment (Atomic Claim)
`POST /api/delivery-partner/assignments/{id}/accept`

- **Description:** Executes atomic conditional update claiming the assignment. First valid claim wins; losing concurrent claims return 409.
- **Headers:**
  - `Authorization: Bearer <delivery_partner_jwt>`
  - `Idempotency-Key: <uuid-string>` *(Mandatory)*
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "message": "Assignment successfully accepted.",
    "assignmentId": "ASN-7b92f01a89c2",
    "deliveryId": "del-8f12a34b",
    "status": "ASSIGNED",
    "assignedAt": "2026-11-28T08:54:15.000Z"
  }
  ```
- **Response `409 Conflict`:**
  ```json
  {
    "detail": "ASSIGNMENT_ALREADY_CLAIMED_OR_EXPIRED"
  }
  ```

---

### 1.3 Reject Assignment
`POST /api/delivery-partner/assignments/{id}/reject`

- **Description:** Explicit manual rejection of an offer. Increments consecutive rejection counter; triggers a 15-minute cooldown on the 3rd rejection.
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

### 1.4 Active Delivery
`GET /api/delivery-partner/deliveries/active`

- **Description:** Returns the partner's currently active delivery job.
- **Headers:** `Authorization: Bearer <delivery_partner_jwt>`
- **Response `200 OK` (Pre-Pickup — Customer Details Masked):**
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
      "updatedAt": "2026-11-28T08:54:15.000Z"
    }
  }
  ```
- **Response `200 OK` (Post-Pickup — Unmasked):**
  ```json
  {
    "success": true,
    "hasActiveDelivery": true,
    "delivery": {
      "status": "ITEM_VERIFIED",
      "drop": {
        "address": "Flat 402, Coral Woods, HSR Layout, Bengaluru",
        "contactPhone": "+919876500000",
        "fullAddressMasked": false
      },
      "nextValidStep": "OUT_FOR_DELIVERY"
    }
  }
  ```

---

### 1.5 Delivery Step Progression
`POST /api/delivery-partner/deliveries/{id}/step`

- **Description:** Progresses physical delivery status along the verified state machine.
- **Headers:**
  - `Authorization: Bearer <delivery_partner_jwt>`
  - `Idempotency-Key: <uuid-string>` *(Mandatory)*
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
    "updatedAt": "2026-11-28T08:56:30.000Z"
  }
  ```
- **Allowed Step Actions:**
  - `ASSIGNED` $\rightarrow$ `LENDER_REACHED` $\rightarrow$ `ITEM_VERIFIED` $\rightarrow$ `OUT_FOR_DELIVERY` $\rightarrow$ `CUSTOMER_REACHED` $\rightarrow$ `DELIVERED`
  - Exceptions: `PICKUP_FAILED`, `DELIVERY_FAILED`, `CANCELLED`

---

## 2. ADMINISTRATOR DISPATCH APIS (`/api/admin/delivery/*`)

### 2.1 View Dispatch Queue
`GET /api/admin/delivery/dispatch-queue`
- **Headers:** `Authorization: Bearer <admin_jwt>`
- **Response `200 OK`:** Returns array of jobs in `QUEUED`, `SEARCHING`, or `EXHAUSTED` states.

### 2.2 Direct Administrative Assignment
`POST /api/admin/delivery/jobs/{id}/assign`
- **Headers:** `Authorization: Bearer <admin_jwt>`
- **Request Body:** `{"partnerId": "PAY-DEL-000001", "notes": "VIP Handover"}`
- **Validation:** Validates partner is `ACTIVE`, approved, online, and not busy. Locks partner `is_busy = 1`.

### 2.3 Administrative Reassignment
`POST /api/admin/delivery/jobs/{id}/reassign`
- **Headers:** `Authorization: Bearer <admin_jwt>`
- **Request Body:** `{"newPartnerId": "PAY-DEL-000002", "reason": "Previous rider delayed"}`
- **Behavior:** Releases previous partner (`is_busy = 0`) and assigns to `newPartnerId` (`is_busy = 1`).

### 2.4 Administrative Cancellation
`POST /api/admin/delivery/jobs/{id}/cancel`
- **Headers:** `Authorization: Bearer <admin_jwt>`
- **Request Body:** `{"reason": "Customer cancelled booking"}`
- **Behavior:** Updates status to `CANCELLED`, cancels queue entry, releases partner (`is_busy = 0`).

---

## 3. WEBSOCKET REAL-TIME CONTRACT

`GET /api/deliveries/{delivery_id}/ws?token=<jwt_token>`

- **Authentication:**
  - Validates `token` query parameter.
  - Delivery Partners authenticate with Bearer JWT carrying `account_type == "delivery_partner"`.
  - Authorized if `partner_id == delivery.delivery_boy_id`.
  - Customers and lenders authenticate via their user JWT.
- **Events Emitted:**
  - `delivery.connected` — Initial handshake confirming tracking.
  - `delivery.assigned` — Driver assigned event.
  - `delivery.status_changed` — Real-time step update.
