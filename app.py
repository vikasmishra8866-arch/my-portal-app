import os
import uuid
from datetime import datetime
from typing import Dict, Any, Optional

import requests
from fastapi import FastAPI, Request, HTTPException, status, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from pymongo import MongoClient, errors
from passlib.context import CryptContext

# ==============================================================================
# CONFIGURATION & CONSTANTS
# ==============================================================================
MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb+srv://vikasmishra8866_db_user:q4yhveDyGgj6N5Ys@cluster0.gwagepi.mongodb.net/?appName=Cluster0"
)
TELEGRAM_BOT_TOKEN = os.getenv(
    "TELEGRAM_BOT_TOKEN",
    "8643283794:AAF7A0nxM_AAukQOy51J9kKTdfOEu-gOGXQ"
)
TELEGRAM_ADMIN_CHAT_ID = os.getenv(
    "TELEGRAM_ADMIN_CHAT_ID",
    "8204069256"
)

TELEGRAM_API_URL = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

# ==============================================================================
# APP & DATABASE SETUP
# ==============================================================================
app = FastAPI(title="Parivahan Portal Backend", version="1.0.0")

# Setup Jinja2 Templates & Static directory setup
templates = Jinja2Templates(directory="templates")
if os.path.exists("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")

# MongoDB Connection
try:
    mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = mongo_client["parivahan_portal"]
    
    users_collection = db["users"]
    payment_requests_collection = db["payment_requests"]
    
    # Ensure indexes
    users_collection.create_index("mobile_number", unique=True)
    payment_requests_collection.create_index("request_id", unique=True)
except errors.ConnectionFailure as e:
    print(f"CRITICAL: Failed to connect to MongoDB Atlas: {e}")

# Password Hashing Engine
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ==============================================================================
# PYDANTIC SCHEMAS
# ==============================================================================
class UserRegisterSchema(BaseModel):
    mobile_number: str = Field(..., regex=r"^[6-9]\d{9}$")
    password: str = Field(..., min_length=6)

class UserLoginSchema(BaseModel):
    mobile_number: str = Field(..., regex=r"^[6-9]\d{9}$")
    password: str

class RequestPlanSchema(BaseModel):
    mobile_number: str = Field(..., regex=r"^[6-9]\d{9}$")
    plan_amount: float = Field(..., gt=0)
    points_to_add: int = Field(..., gt=0)

# ==============================================================================
# HELPER FUNCTIONS & TELEGRAM UTILITIES
# ==============================================================================
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def send_telegram_message(text: str, reply_markup: Optional[Dict[str, Any]] = None):
    """Sends a text message to Telegram Admin."""
    payload = {
        "chat_id": TELEGRAM_ADMIN_CHAT_ID,
        "text": text,
        "parse_mode": "HTML"
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
        
    try:
        requests.post(f"{TELEGRAM_API_URL}/sendMessage", json=payload, timeout=5)
    except Exception as e:
        print(f"Error sending Telegram message: {e}")

def edit_telegram_message(chat_id: int, message_id: int, text: str):
    """Edits an existing Telegram message to show updated approval status."""
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML"
    }
    try:
        requests.post(f"{TELEGRAM_API_URL}/editMessageText", json=payload, timeout=5)
    except Exception as e:
        print(f"Error editing Telegram message: {e}")

# ==============================================================================
# PAGE ROUTES
# ==============================================================================
@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/dashboard", response_class=HTMLResponse)
async def read_dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})

# ==============================================================================
# AUTHENTICATION APIS
# ==============================================================================
@app.post("/api/register")
async def register_user(user: UserRegisterSchema, background_tasks: BackgroundTasks):
    # 1. Check if user already exists
    existing_user = users_collection.find_one({"mobile_number": user.mobile_number})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mobile number already registered."
        )

    # 2. Hash Password & Prepare Record
    hashed_password = get_password_hash(user.password)
    user_doc = {
        "mobile_number": user.mobile_number,
        "password_hash": hashed_password,
        "points": 0,
        "created_at": datetime.utcnow()
    }

    # 3. Save to MongoDB
    users_collection.insert_one(user_doc)

    # 4. Trigger Telegram Notification
    telegram_text = f"🆕 <b>New User Registered</b>\n📱 Mobile: <code>+91{user.mobile_number}</code>"
    background_tasks.add_task(send_telegram_message, telegram_text)

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={"success": True, "message": "Account created successfully."}
    )

@app.post("/api/login")
async def login_user(user: UserLoginSchema):
    # 1. Fetch user from DB
    db_user = users_collection.find_one({"mobile_number": user.mobile_number})
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid mobile number or password."
        )

    # 2. Verify Password
    if not verify_password(user.password, db_user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid mobile number or password."
        )

    # 3. Generate Simple Session Token (Can be upgraded to JWT)
    session_token = f"sess_{uuid.uuid4().hex}"

    return {
        "success": True,
        "message": "Login successful.",
        "token": session_token,
        "user": {
            "mobile_number": db_user["mobile_number"],
            "points": db_user.get("points", 0)
        }
    }

# ==============================================================================
# PLAN REQUEST & TELEGRAM APPROVAL APIS
# ==============================================================================
@app.post("/api/request-plan")
async def request_plan(plan: RequestPlanSchema, background_tasks: BackgroundTasks):
    # 1. Verify User Exists
    user = users_collection.find_one({"mobile_number": plan.mobile_number})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found."
        )

    # 2. Create Payment Request Record
    request_id = f"REQ_{uuid.uuid4().hex[:8].upper()}"
    req_doc = {
        "request_id": request_id,
        "mobile_number": plan.mobile_number,
        "plan_amount": plan.plan_amount,
        "points_to_add": plan.points_to_add,
        "status": "Pending",
        "created_at": datetime.utcnow()
    }
    payment_requests_collection.insert_one(req_doc)

    # 3. Build Interactive Telegram Message with Inline Buttons
    message_text = (
        f"💳 <b>New Recharge Request!</b>\n\n"
        f"🆔 Request ID: <code>{request_id}</code>\n"
        f"📱 Mobile: <code>+91{plan.mobile_number}</code>\n"
        f"💰 Plan Amount: ₹{plan.plan_amount}\n"
        f"✨ Points to Add: {plan.points_to_add}"
    )

    inline_keyboard = {
        "inline_keyboard": [
            [
                {
                    "text": "✅ Approve Plan",
                    "callback_data": f"approve_{request_id}"
                },
                {
                    "text": "❌ Reject",
                    "callback_data": f"reject_{request_id}"
                }
            ]
        ]
    }

    background_tasks.add_task(send_telegram_message, message_text, inline_keyboard)

    return {
        "success": True,
        "message": "Plan request submitted. Awaiting Admin Approval.",
        "request_id": request_id
    }

# ==============================================================================
# TELEGRAM WEBHOOK / CALLBACK HANDLER
# ==============================================================================
@app.post("/telegram-webhook")
async def telegram_webhook(request: Request):
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"status": "invalid json"}, status_code=400)

    # Handle Callback Queries (Button Clicks)
    if "callback_query" in data:
        callback = data["callback_query"]
        callback_id = callback["id"]
        callback_data = callback.get("data", "")
        message = callback["message"]
        chat_id = message["chat"]["id"]
        message_id = message["message_id"]

        # Parse Action & Request ID
        if "_" not in callback_data:
            return {"status": "ignored"}

        action, request_id = callback_data.split("_", 1)

        # Retrieve Payment Request
        req_doc = payment_requests_collection.find_one({"request_id": request_id})
        
        if not req_doc:
            # Answer callback to clear Telegram loading state
            requests.post(f"{TELEGRAM_API_URL}/answerCallbackQuery", json={
                "callback_query_id": callback_id,
                "text": "Error: Request record not found in Database."
            })
            return {"status": "not_found"}

        if req_doc["status"] != "Pending":
            requests.post(f"{TELEGRAM_API_URL}/answerCallbackQuery", json={
                "callback_query_id": callback_id,
                "text": f"Request has already been {req_doc['status']}."
            })
            return {"status": "already_processed"}

        # Process Approval
        if action == "approve":
            # Update Payment Status
            payment_requests_collection.update_one(
                {"request_id": request_id},
                {"$set": {"status": "Approved", "approved_at": datetime.utcnow()}}
            )

            # Credit Points to User
            users_collection.update_one(
                {"mobile_number": req_doc["mobile_number"]},
                {"$inc": {"points": req_doc["points_to_add"]}}
            )

            # Update Message UI in Telegram
            updated_text = (
                f"✅ <b>APPROVED: Points Credited to User</b>\n\n"
                f"🆔 Request ID: <code>{request_id}</code>\n"
                f"📱 Mobile: <code>+91{req_doc['mobile_number']}</code>\n"
                f"💰 Amount: ₹{req_doc['plan_amount']}\n"
                f"✨ Points Added: +{req_doc['points_to_add']}"
            )
            edit_telegram_message(chat_id, message_id, updated_text)

            # Answer Telegram popup
            requests.post(f"{TELEGRAM_API_URL}/answerCallbackQuery", json={
                "callback_query_id": callback_id,
                "text": "Plan Approved and Points Credited!"
            })

        # Process Rejection
        elif action == "reject":
            # Update Payment Status
            payment_requests_collection.update_one(
                {"request_id": request_id},
                {"$set": {"status": "Rejected", "rejected_at": datetime.utcnow()}}
            )

            # Update Message UI in Telegram
            updated_text = (
                f"❌ <b>REJECTED BY ADMIN</b>\n\n"
                f"🆔 Request ID: <code>{request_id}</code>\n"
                f"📱 Mobile: <code>+91{req_doc['mobile_number']}</code>\n"
                f"💰 Amount: ₹{req_doc['plan_amount']}"
            )
            edit_telegram_message(chat_id, message_id, updated_text)

            # Answer Telegram popup
            requests.post(f"{TELEGRAM_API_URL}/answerCallbackQuery", json={
                "callback_query_id": callback_id,
                "text": "Plan request rejected."
            })

    return {"status": "ok"}

# ==============================================================================
# EXECUTION ENTRY POINT
# ==============================================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
