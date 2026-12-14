from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class UserPermissionOut(BaseModel):
    can_view_all_projects: bool = False
    can_view_confidential_docs: bool = False
    can_access_ecm: bool = False
    can_view_all_manhours: bool = False
    can_view_all_reports: bool = False

    model_config = {"from_attributes": True}


class UserPermissionUpdateRequest(BaseModel):
    can_view_all_projects: Optional[bool] = None
    can_view_confidential_docs: Optional[bool] = None
    can_access_ecm: Optional[bool] = None
    can_view_all_manhours: Optional[bool] = None
    can_view_all_reports: Optional[bool] = None


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    role_level: int = 2
    department_id: Optional[int] = None
    department_code: Optional[str] = None
    department_name: Optional[str] = None
    job_title: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool
    theme_preference: str = "system"
    last_login_at: Optional[datetime] = None
    created_at: datetime
    permissions: UserPermissionOut = UserPermissionOut()

    @classmethod
    def from_orm_user(cls, user) -> "UserOut":
        perms = (
            UserPermissionOut.model_validate(user.permissions)
            if getattr(user, "permissions", None) is not None
            else UserPermissionOut()
        )
        role_name = user.role.name if user.role else ""
        default_lvl = {"super_admin": 0, "department_admin": 1, "employee": 2}.get(role_name, 2)
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=role_name,
            role_level=getattr(user.role, "role_level", default_lvl) if user.role else default_lvl,
            department_id=user.department_id,
            department_code=user.department.code if user.department else None,
            department_name=user.department.name if user.department else None,
            job_title=user.job_title,
            phone=user.phone,
            is_active=user.is_active,
            theme_preference=getattr(user, "theme_preference", "system") or "system",
            last_login_at=user.last_login_at,
            created_at=user.created_at,
            permissions=perms,
        )


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    job_title: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=50)
    theme_preference: Optional[str] = Field(default=None, max_length=20)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: str
    department_id: Optional[int] = None
    job_title: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool = True


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role: Optional[str] = None
    department_id: Optional[int] = None
    job_title: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None
    reset_password: Optional[str] = Field(default=None, min_length=8, max_length=128)
