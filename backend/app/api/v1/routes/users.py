
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import get_db, get_current_user
from app.repositories.user_repository import UserRepository
from app.services.user_service import UserService
from app.schemas.user import UserCreate, UserResponse

from fastapi.security import OAuth2PasswordRequestForm
from app.schemas.token import Token
from app.core.security import create_access_token
from app.core import rate_limit
from app.models.user import User





router = APIRouter(prefix="/users", tags=["Users"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
):
    repository = UserRepository(db)
    service = UserService(repository)

    try:
        return service.register_user(user_data)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        )

@router.post("/login",response_model = Token)
def login_user(
    request: Request,
    form_data : OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    repository = UserRepository(db)
    service = UserService(repository)

    # Limited per client and account, and per client across accounts
    client_host = request.client.host if request.client else "unknown"
    account = form_data.username.strip().lower()
    ticket = rate_limit.acquire(client_host, account)

    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(rate_limit.WINDOW_SECONDS)},
        )

    user = service.authenticate_user(
        identifier = form_data.username,
        password= form_data.password,
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect Email or Password",
            headers={"WWW-Authenticate":"Bearer"},
        )

    rate_limit.succeed(client_host, account, ticket)

    access_token = create_access_token(
        data = {"sub": str(user.id)}
    )

    return {
        "access_token": access_token,
        "token_type":"bearer",
    }


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(get_current_user),
):
    return current_user