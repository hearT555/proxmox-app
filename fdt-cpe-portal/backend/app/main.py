import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urljoin
from uuid import UUID, uuid4

import requests
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from cryptography.fernet import Fernet
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import Boolean, DateTime, Integer, String, Text, create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://portal:local-development-only@localhost:5432/fdt_portal",
)
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class VMRequest(Base):
    __tablename__ = "vm_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(48), nullable=False, unique=True)
    owner: Mapped[str] = mapped_column(String(254), nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    vm_user: Mapped[str] = mapped_column(String(32), nullable=False, default="ubuntu", server_default="ubuntu")
    password_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    proxmox_node: Mapped[str] = mapped_column(String(32), nullable=False)
    vcpus: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_mib: Mapped[int] = mapped_column(Integer, nullable=False)
    disk_gib: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    is_recovery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    instance_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    private_ip: Mapped[str | None] = mapped_column(String(48), nullable=True)
    status_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    @property
    def has_password(self) -> bool:
        return bool(self.password_ciphertext)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "ALTER TABLE vm_requests "
                "ADD COLUMN IF NOT EXISTS vm_user VARCHAR(32) NOT NULL DEFAULT 'ubuntu'"
            )
        )
        connection.execute(
            text("ALTER TABLE vm_requests ADD COLUMN IF NOT EXISTS is_recovery BOOLEAN NOT NULL DEFAULT false")
        )
        connection.execute(text("ALTER TABLE vm_requests ADD COLUMN IF NOT EXISTS password_ciphertext TEXT"))
    yield


app = FastAPI(title="FDT CPE Infrastructure Portal API", version="0.1.0", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    # Validation errors may otherwise echo the submitted password.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]})


def password_cipher() -> Fernet:
    try:
        return Fernet(os.environ["PORTAL_PASSWORD_KEY"].encode())
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="VM password encryption is not configured.")
origins = [value.strip() for value in os.getenv("API_CORS_ORIGINS", "http://localhost:8080").split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "X-Provision-Token"],
)


class RequestCreate(BaseModel):
    name: str = Field(min_length=3, max_length=48, pattern=r"^[a-z][a-z0-9-]*$")
    owner: str = Field(min_length=3, max_length=254)
    purpose: str = Field(min_length=3, max_length=200)
    vm_user: str = Field(default="ubuntu", min_length=1, max_length=32)
    vm_password: SecretStr | None = None
    proxmox_node: Literal["pve12", "pveCPE13", "pveCPE14"]
    vcpus: Literal[2, 4]
    memory_mib: Literal[2048, 4096, 8192]
    disk_gib: Literal[20, 40, 60, 80]

    @field_validator("vm_password")
    @classmethod
    def validate_password(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not 12 <= len(value.get_secret_value()) <= 128:
            raise ValueError("VM password must contain 12 to 128 characters")
        if value is not None and any(c in value.get_secret_value() for c in "\r\n\x00"):
            raise ValueError("VM password cannot contain line breaks or null characters")
        return value

    @field_validator("owner")
    @classmethod
    def validate_owner(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", normalized):
            raise ValueError("owner must be a valid email address")
        return normalized

    @field_validator("purpose")
    @classmethod
    def normalize_purpose(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("purpose must contain at least 3 characters")
        return normalized

    @field_validator("vm_user")
    @classmethod
    def validate_vm_user(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", normalized) or normalized == "root":
            raise ValueError("vm_user must be 1-32 lowercase letters, digits, '_' or '-', and cannot be root")
        return normalized


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    owner: str
    purpose: str
    vm_user: str
    has_password: bool
    disk_gib: int
    status: str
    is_recovery: bool
    instance_id: str | None
    private_ip: str | None
    proxmox_node: str
    vcpus: int
    memory_mib: int
    status_message: str | None
    created_at: datetime
    updated_at: datetime


class InternalStatusUpdate(BaseModel):
    status: Literal["provisioning", "ready", "failed", "deleting", "deleted", "delete_failed"]
    message: str | None = Field(default=None, max_length=1000)
    instance_id: str | None = Field(default=None, max_length=16, pattern=r"^[0-9]+$")
    private_ip: str | None = Field(default=None, max_length=48, pattern=r"^[0-9.]+/[0-9]{1,2}$")


def require_provision_token(token: str | None = Header(default=None, alias="X-Provision-Token")):
    expected = os.getenv("PROVISION_CALLBACK_TOKEN", "")
    if not expected or not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid service token")


def request_to_jenkins(vm: VMRequest, deletion: bool = False) -> None:
    base_url = os.getenv("JENKINS_URL", "").strip().rstrip("/") + "/"
    job_path = os.getenv("JENKINS_DELETE_JOB", "job/vm-deletion").strip().strip("/") if deletion else os.getenv("JENKINS_JOB", "").strip().strip("/")
    username = os.getenv("JENKINS_USER", "")
    api_token = os.getenv("JENKINS_API_TOKEN", "")
    if not base_url.strip("/") or not job_path or not username or not api_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Jenkins is not configured. Ask an administrator to connect the provisioning pipeline.",
        )

    auth = (username, api_token)
    params = {
        "REQUEST_ID": vm.id,
        "VM_NAME": vm.name,
        "OWNER": vm.owner,
        "PURPOSE": vm.purpose,
        "PROXMOX_NODE": vm.proxmox_node,
        "VCPUS": str(vm.vcpus),
        "MEMORY_MIB": str(vm.memory_mib),
        "DISK_GIB": str(vm.disk_gib),
    }
    if deletion:
        params = {"REQUEST_ID": vm.id}
    try:
        crumb_response = requests.get(urljoin(base_url, "crumbIssuer/api/json"), auth=auth, timeout=8)
        headers = {}
        if crumb_response.ok:
            crumb = crumb_response.json()
            headers[crumb["crumbRequestField"]] = crumb["crumb"]
        build_response = requests.post(
            urljoin(base_url, job_path + "/buildWithParameters"),
            auth=auth,
            headers=headers,
            params=params,
            timeout=15,
        )
        build_response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not queue the Jenkins provisioning job.",
        ) from exc


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/requests", response_model=list[RequestOut])
def list_requests(db: Session = Depends(get_db)):
    return list(db.scalars(select(VMRequest).order_by(VMRequest.created_at.desc())).all())


@app.post("/api/requests", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def create_request(payload: RequestCreate, request: Request, db: Session = Depends(get_db)):
    duplicate = db.scalar(select(VMRequest).where(VMRequest.name == payload.name))
    if duplicate:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="VM name is already in use")
    ciphertext = None
    if payload.vm_password is not None:
        proxy_token = os.getenv("PORTAL_PROXY_TOKEN", "")
        supplied_token = request.headers.get("x-portal-proxy-token", "")
        if (request.headers.get("x-forwarded-proto", "").lower() != "https" or not proxy_token
                or not hmac.compare_digest(proxy_token, supplied_token)):
            raise HTTPException(status_code=400, detail="Use the HTTPS portal to submit a VM password.")
        ciphertext = password_cipher().encrypt(payload.vm_password.get_secret_value().encode()).decode()
    vm = VMRequest(**payload.model_dump(exclude={"vm_password"}), password_ciphertext=ciphertext)
    db.add(vm)
    db.commit()
    db.refresh(vm)
    return vm


class DeleteRequest(BaseModel):
    confirmation: str


@app.post("/api/requests/{request_id}/delete", response_model=RequestOut)
def delete_request(request_id: UUID, payload: DeleteRequest, db: Session = Depends(get_db)):
    vm = db.scalar(select(VMRequest).where(VMRequest.id == str(request_id)).with_for_update())
    if vm is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if vm.status not in {"ready", "delete_failed"} or not vm.instance_id:
        raise HTTPException(status_code=409, detail="Only a reported Portal VM can be queued for deletion")
    if payload.confirmation != vm.name:
        raise HTTPException(status_code=400, detail="Type the exact VM name to confirm")
    vm.status = "delete_queued"
    vm.status_message = "Deletion queued; an operator must review the plan and approve."
    db.commit()
    db.refresh(vm)
    try:
        request_to_jenkins(vm, deletion=True)
    except HTTPException as exc:
        db.refresh(vm)
        if vm.status == "delete_queued":
            if exc.status_code == 503:
                vm.status = "delete_failed"
                vm.status_message = "Deletion job is not configured."
            else:
                vm.status_message = "Queue result unknown. Check Jenkins before retrying."
            db.commit()
        raise HTTPException(status_code=exc.status_code, detail=vm.status_message) from exc
    return vm


@app.post("/api/requests/{request_id}/provision", response_model=RequestOut)
def provision_request(request_id: UUID, db: Session = Depends(get_db)):
    vm = db.get(VMRequest, str(request_id))
    if vm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    if vm.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Request was already queued")
    vm.status = "queued"
    vm.status_message = "Queued in Jenkins; waiting for an operator to approve the run."
    db.commit()
    db.refresh(vm)
    try:
        request_to_jenkins(vm)
    except HTTPException:
        vm.status = "pending"
        vm.status_message = None
        db.commit()
        raise
    return vm


@app.post("/api/requests/{request_id}/recover", response_model=RequestOut)
def recover_request(request_id: UUID, db: Session = Depends(get_db)):
    vm = db.scalar(select(VMRequest).where(VMRequest.id == str(request_id)).with_for_update())
    if vm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    if vm.status != "failed" or vm.instance_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only failed requests without a reported VM can be recovered")
    vm.status = "queued"
    vm.is_recovery = True
    vm.status_message = "Recovery queued; an operator must verify the existing VM and review the plan."
    db.commit()
    db.refresh(vm)
    try:
        request_to_jenkins(vm)
    except HTTPException as exc:
        db.refresh(vm)
        if vm.status == "queued":
            if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
                vm.status = "failed"
                vm.status_message = "Jenkins is not configured."
            else:
                vm.status_message = "Queue result unknown. Check Jenkins before retrying."
            db.commit()
        raise HTTPException(
            status_code=exc.status_code,
            detail=vm.status_message or "Check Jenkins for the recovery run.",
        ) from exc
    return vm


@app.get(
    "/api/internal/requests/{request_id}",
    response_model=RequestOut,
    dependencies=[Depends(require_provision_token)],
)
def get_request_for_jenkins(request_id: UUID, db: Session = Depends(get_db)):
    vm = db.get(VMRequest, str(request_id))
    if vm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    return vm


@app.get("/api/internal/requests/{request_id}/password", dependencies=[Depends(require_provision_token)])
def get_encrypted_password(request_id: UUID, db: Session = Depends(get_db)):
    vm = db.get(VMRequest, str(request_id))
    if vm is None or vm.status != "provisioning" or not vm.password_ciphertext:
        raise HTTPException(status_code=404, detail="No password available for this provisioning request")
    return JSONResponse({"ciphertext": vm.password_ciphertext}, headers={"Cache-Control": "no-store"})


@app.patch(
    "/api/internal/requests/{request_id}/status",
    response_model=RequestOut,
    dependencies=[Depends(require_provision_token)],
)
def update_request_status(
    request_id: UUID,
    payload: InternalStatusUpdate,
    db: Session = Depends(get_db),
):
    vm = db.scalar(select(VMRequest).where(VMRequest.id == str(request_id)).with_for_update())
    if vm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    allowed = {
        "queued": {"provisioning", "failed"},
        "provisioning": {"ready", "failed"},
        "delete_queued": {"deleting", "delete_failed"},
        "deleting": {"deleted", "delete_failed"},
    }
    if payload.status not in allowed.get(vm.status, set()):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invalid status transition")
    vm.status = payload.status
    if payload.status == "ready":
        vm.password_ciphertext = None
    vm.status_message = payload.message
    if payload.instance_id:
        vm.instance_id = payload.instance_id
    if payload.private_ip:
        vm.private_ip = payload.private_ip
    db.commit()
    db.refresh(vm)
    return vm
