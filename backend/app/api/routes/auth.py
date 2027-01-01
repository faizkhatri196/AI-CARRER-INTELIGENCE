import re
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime, timezone
from typing import Dict, Any
from app.database.connection import db
from app.models.schemas import UserRegister, UserLogin, TokenResponse
from app.core.security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse)
async def register_user(user: UserRegister):
    clean_email = (user.email or "").strip().lower()
    clean_name = (user.name or "").strip()
    clean_password = (user.password or "").strip()

    if not re.match(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$", clean_email):
        raise HTTPException(status_code=400, detail="Invalid email format. Please enter a valid address (e.g. name@example.com).")

    if len(clean_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters long.")

    existing = await db.users.find_one({"email": clean_email})
    if existing:
        raise HTTPException(status_code=400, detail="This email is already registered. Please sign in instead.")

    user_role = user.role if user.role in ("candidate", "recruiter") else "candidate"
    org = (user.organization or "").strip() or "Independent"
    hashed = hash_password(clean_password)
    user_doc = {
        "name": clean_name or "User",
        "email": clean_email,
        "password": hashed,
        "role": user_role,
        "organization": org,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    result = await db.users.insert_one(user_doc)
    user_id = str(result.inserted_id)

    token = create_access_token({
        "sub": user_id,
        "name": clean_name or "User",
        "role": user_role,
        "organization": org,
    })
    return TokenResponse(
        token=token,
        user_id=user_id,
        name=clean_name or "User",
        email=clean_email,
        role=user_role,
        organization=org,
    )


@router.post("/login", response_model=TokenResponse)
async def login_user(user: UserLogin):
    clean_email = (user.email or "").strip().lower()
    clean_password = (user.password or "").strip()

    db_user = await db.users.find_one({"email": clean_email})
    if not db_user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    if not verify_password(clean_password, db_user.get("password", "")):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    user_id = str(db_user.get("_id") or db_user.get("id"))
    user_name = db_user.get("name", "User")
    user_role = db_user.get("role", "candidate")
    user_org = db_user.get("organization") or "Independent"

    token = create_access_token({
        "sub": user_id,
        "name": user_name,
        "role": user_role,
        "organization": user_org,
    })

    return TokenResponse(
        token=token,
        user_id=user_id,
        name=user_name,
        email=clean_email,
        role=user_role,
        organization=user_org,
    )


@router.get("/me")
async def get_authenticated_user(current_user: Dict[str, Any] = Depends(get_current_user)):
    return {
        "user_id": current_user.get("sub"),
        "name": current_user.get("name"),
        "role": current_user.get("role"),
        "organization": current_user.get("organization", "Independent"),
    }

