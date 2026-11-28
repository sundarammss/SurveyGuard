from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user, hash_password, require_role
from app.database import get_db
from app.models import User, Workspace, WorkspaceInvitation

router = APIRouter(prefix="/api/workspaces", tags=["Workspaces"])


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    owner_email: EmailStr


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Literal["organization", "enumerator"] = "enumerator"


class InvitationAccept(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=72)


def _digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def _invite(db, workspace_id: int, email: str, role: str) -> dict:
    email = email.lower()
    if db.query(User.id).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account already exists for this email")
    token = token_urlsafe(32)
    expires = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)
    db.add(WorkspaceInvitation(
        token_digest=_digest(token), workspace_id=workspace_id,
        email=email, role=role, expires_at=expires,
    ))
    db.commit()
    return {"workspace_id": workspace_id, "token": token, "expires_at": expires.isoformat() + "Z"}


def require_platform_admin(admin: User = Depends(require_role("admin"))) -> User:
    if admin.role != "admin" or admin.workspace_id is not None:
        raise HTTPException(status_code=403, detail="Platform administrator required")
    return admin


@router.get("")
def list_organizations(
    db: Session = Depends(get_db),
    admin: User = Depends(require_platform_admin),
):
    owners = (
        db.query(User.workspace_id, func.count(User.id).label("count"))
        .filter(User.role.in_(("organization", "admin")), User.workspace_id.is_not(None))
        .group_by(User.workspace_id)
        .subquery()
    )
    rows = (
        db.query(Workspace.id, Workspace.name, owners.c.count)
        .outerjoin(owners, Workspace.id == owners.c.workspace_id)
        .order_by(Workspace.name, Workspace.id)
    )
    return [
        {"id": workspace_id, "name": name, "administrator_count": count or 0}
        for workspace_id, name, count in rows
    ]


@router.post("", status_code=201)
def create_workspace(
    body: WorkspaceCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_platform_admin),
):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Workspace name is required")
    workspace = Workspace(name=name)
    db.add(workspace)
    db.flush()
    return {**_invite(db, workspace.id, body.owner_email, "organization"), "name": name}


@router.get("/current")
def current_workspace(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    workspace = db.get(Workspace, user.workspace_id) if user.workspace_id is not None else None
    return {"id": user.workspace_id, "name": workspace.name if workspace else "Legacy workspace"}


@router.post("/invitations", status_code=201)
def invite_member(
    body: InvitationCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    if admin.workspace_id is None:
        raise HTTPException(status_code=409, detail="Create a workspace first")
    return _invite(db, admin.workspace_id, body.email, body.role)


@router.post("/invitations/accept", status_code=201)
def accept_invitation(body: InvitationAccept, db: Session = Depends(get_db)):
    digest = _digest(body.token)
    invitation = db.get(WorkspaceInvitation, digest)
    if invitation is None or invitation.expires_at <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(status_code=404, detail="Invitation unavailable")
    name = body.name.strip()
    if not name or len(body.password.encode()) > 72:
        raise HTTPException(status_code=422, detail="Provide a name and a password of at most 72 bytes")
    email, role, workspace_id = invitation.email, invitation.role, invitation.workspace_id
    consumed = db.execute(delete(WorkspaceInvitation).where(
        WorkspaceInvitation.token_digest == digest,
    )).rowcount
    if not consumed:
        raise HTTPException(status_code=404, detail="Invitation unavailable")
    db.add(User(
        workspace_id=workspace_id, role=role,
        email=email, name=name, password_hash=hash_password(body.password),
    ))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account already exists for this email") from exc
    return {"email": email, "role": role}
