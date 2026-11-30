# Payent — Dual Project Execution & End-to-End Booking Guide
### Marketplace Web + FastAPI Backend + Delivery Partner Android App

This unified guide explains how to configure, run, and test both projects simultaneously on a single development machine, followed by the complete step-by-step procedure to book an item on the marketplace and fulfill it through the delivery partner mobile app.

---

## 1. System Architecture & Topology

```mermaid
flowchart TD
    subgraph Host["Developer Machine (localhost)"]
        BE["FastAPI Backend Service\n(Port 8001 / 0.0.0.0)"]
        DB[("TiDB Serverless / Mock Memory")]
        BE <--> DB
        
        FE["Marketplace Web Frontend\n(Vite Dev Server: Port 5173)"]
        FE -- "/api/* proxy" --> BE
    end

    subgraph AndroidEnv["Android Environment"]
        EMU["Android Emulator (AVD)\nor Physical Phone"]
        APP["Payent Delivery App\n(com.payent.delivery)"]
        EMU --- APP
        APP -- "http://10.0.2.2:8001\n(or adb reverse)" --> BE
    end

    Customer["Customer / Renter\n(Web Browser)"] --> FE
    Partner["Delivery Partner / Rider\n(Mobile Screen)"] --> APP
```

---

## 2. Port & Network Configuration (Critical Setup)

The system components communicate over local HTTP. Ensure the network targets match across both projects before launching.

| Component | Default Host & Port | Configuration Location | Notes |
|---|---|---|---|
| **FastAPI Backend** | `http://0.0.0.0:8001` | `backend/main.py` | Bind to `0.0.0.0` so the emulator/LAN can reach it. |
| **Marketplace Web** | `http://localhost:5173` | `frontend/vite.config.ts` | Automatically proxies `/api/*` to `http://127.0.0.1:8001`. |
| **Android (Emulator)**| `http://10.0.2.2:8001/` | `gradle.properties` | `10.0.2.2` is Android emulator's alias for the host machine. |
| **Android (Physical)**| `http://localhost:8001/` | Terminal (via ADB) | Requires `adb reverse tcp:8001 tcp:8001` over USB cable. |

> [!IMPORTANT]
> **Check your `gradle.properties` in `C:\payentdelivery_app\delivery_app`:**
> Verify line 22 points to port **8001**:
> ```properties
> PAYENT_API_BASE_URL_DEBUG=http://10.0.2.2:8001/
> ```
> *(If it is set to `http://10.0.2.2:8000/`, change it to `8001` or launch the backend on port `8000`).*

---

## 3. Step-by-Step: Running Both Projects Simultaneously

Open **three separate terminal tabs** on your development machine (or use Android Studio for Terminal 3):

### Terminal 1 — Start the FastAPI Backend
```powershell
cd c:\payernt-main\backend
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8001
```
* **Verify Backend is Live**: Open [http://localhost:8001/api/health](http://localhost:8001/api/health) in your browser. You should see `{"status": "healthy"}`.
* **API Documentation**: [http://localhost:8001/docs](http://localhost:8001/docs)

---

### Terminal 2 — Start the Marketplace Web Frontend
```powershell
cd c:\payernt-main\frontend
npm run dev
```
* **Verify Frontend is Live**: Open [http://localhost:5173](http://localhost:5173).
* The Vite dev server will load the customer marketplace storefront.

---

### Terminal 3 — Launch the Delivery Partner Android App

#### Method A: Android Studio (Recommended)
1. Launch **Android Studio**.
2. Click **File > Open...** and select `C:\payentdelivery_app\delivery_app`.
3. Open the **Build Variants** tab (bottom left) and select **`debug`**.
4. Start an Android Virtual Device (AVD) from the **Device Manager**.
5. Click **Run 'app'** (`Shift + F10`). The app will install and open on the emulator screen.

#### Method B: Command Line (Gradle + ADB)
If you prefer running from PowerShell:
```powershell
cd C:\payentdelivery_app\delivery_app
# 1. Build Debug APK
.\gradlew assembleDebug --console=plain

# 2. Install to active emulator or connected device
adb install -r app\build\outputs\apk\debug\app-debug.apk

# 3. Launch the app
adb shell monkey -p com.payent.delivery -c android.intent.category.LAUNCHER 1
```

*(Note for physical USB-connected phones: Run `adb reverse tcp:8001 tcp:8001` once after plugging in).*

---

## 4. End-to-End Booking and Fulfillment Walkthrough

Follow these steps in order to test the complete lifecycle:

```mermaid
sequenceDiagram
    autonumber
    actor Customer as Customer (Web)
    participant Web as Marketplace Frontend
    participant API as FastAPI Backend
    participant Android as Delivery Partner App
    actor Partner as Delivery Partner (Mobile)

    Partner->>Android: Register / Log In
    Partner->>Android: Toggle Switch to "Online"
    Android->>API: POST /api/delivery-partner/status {"isOnline": true}
    
    Customer->>Web: Browse Catalog (e.g. Sony FX3)
    Customer->>Web: Select Rental Dates & "Doorstep Delivery"
    Customer->>Web: Enter Address & Submit Booking
    Web->>API: POST /api/orders
    API->>API: enqueue_order_for_dispatch()
    
    API->>Android: Broadcast Available Assignment
    Android->>Partner: Shows "New Order Available" Dialog
    Partner->>Android: Taps "Accept"
    Android->>API: POST /assignments/{id}/accept
    
    Note over Partner,Android: Pickup Phase
    Partner->>Android: Arrives at Lender & Inspects Gear
    Partner->>Android: Enters Lender Verification PIN
    Android->>API: POST /deliveries/{id}/step (ITEM_VERIFIED)
    
    Note over Partner,Android: Transit Phase
    API-->>Android: Customer Address & Contact Unmasked
    Partner->>Android: Navigates to Customer Location
    
    Note over Customer,Partner: Drop-Off Phase
    Customer-->>Partner: Shares 4-digit Renter PIN (from web orders page)
    Partner->>Android: Enters 4-digit Renter PIN
    Android->>API: POST /deliveries/{id}/step (DELIVERED)
    API-->>Web: Order Status Updated to "Active Rental"
```

---

### Phase A: Partner Goes Online (Android App)
1. Open the **Payent Delivery Partner** app on your emulator/device.
2. Sign in or register:
   - Phone: Enter mobile number (e.g., `9876543210`).
   - Complete OTP verification / password setup.
3. On the **Home Screen**, locate the **Availability Toggle** at the top.
4. Switch to **"Online"**.
   - *Status changes to "Ready for Deliveries"*.
   - The app begins polling for available broadcast assignments.

---

### Phase B: Customer Books Gear (Web Browser)
1. Open [http://localhost:5173](http://localhost:5173) in your browser.
2. Sign in as a customer (or create an account).
3. Select any item from the catalog (e.g., *Sony FX3 Cinema Camera Kit* or *DJI RS3 Pro Gimbal*).
4. Click **Rent Now** / **Book Gear**:
   - **Dates**: Choose rental start and end dates.
   - **Delivery Mode**: Choose **"Doorstep Delivery by Delivery Partner"** (do not choose self-pickup).
   - **Address**: Enter destination street address, city, and phone number.
5. Click **Confirm & Pay** (development mode automatically processes test payment).
6. Once confirmed, navigate to **My Bookings / Orders** to view the order and note the generated **4-digit Renter Verification PIN**.

---

### Phase C: Partner Receives and Accepts Job (Android App)
1. Within 5–10 seconds of booking, the delivery dispatch engine queues the delivery.
2. The Delivery Partner app will trigger the **New Order Alert Dialog**:
   - Displays estimated payout, pickup distance, and drop-off neighborhood.
3. Tap **Accept Order**.
   - The order is assigned to the partner and moves into `ASSIGNED` status.

---

### Phase D: Pickup from Lender
1. On the app's active delivery screen, click **Navigate to Pickup**.
2. Tap **Arrived at Lender Studio**.
3. Complete the physical gear checklist (cables, batteries, sensor condition).
4. Enter the **Lender Handover PIN** provided by the equipment owner.
5. Tap **Verify & Collect Gear**.
   - Delivery step advances to `ITEM_VERIFIED`.
   - Customer's exact delivery address and contact phone number are securely unmasked.

---

### Phase E: Delivery to Customer
1. App status updates to **Out for Delivery**.
2. Navigate to the customer's address.
3. Meet the customer and request their **4-digit Renter PIN** (visible on their Web order dashboard).
4. Enter the PIN on the Android screen and tap **Complete Delivery**.
5. The order transitions to `DELIVERED`, payout is credited to partner earnings, and the rental period officially commences on the marketplace!

---

## 5. Troubleshooting & FAQ

| Problem | Cause | Solution |
|---|---|---|
| **Android shows "Network Error" or "Unable to connect"** | Emulator cannot reach backend on `10.0.2.2:8001`. | Verify backend terminal is running and bound to `0.0.0.0:8001`. Check `gradle.properties` line 22 is `http://10.0.2.2:8001/`. |
| **Physical phone cannot connect** | USB reverse proxy missing. | Run `adb reverse tcp:8001 tcp:8001` in your terminal. |
| **New order alert doesn't appear on Android** | Partner status is offline or in cooldown. | Ensure the top toggle on the Android app is switched to **Online**. Verify partner has no pending active delivery. |
| **Web frontend says "Failed to fetch /api/..."** | Vite proxy cannot find backend. | Ensure Backend is running in Terminal 1. Refresh [http://localhost:5173](http://localhost:5173). |
| **Where is the Renter Verification PIN?** | PIN security masking. | The customer can view their 4-digit PIN under **Orders > [Active Booking Details]** on the web marketplace. |
