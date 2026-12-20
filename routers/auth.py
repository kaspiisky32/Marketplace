
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.user import UserCreate, UserRead, Token, UserLogin
from app.security import hash_password, verify_password, create_access_token


router = APIRouter(
    prefix="/api/auth",
    tags=["Аутентификация"],
)


def authenticate_user(
    email: str,
    password: str,
    db: Session,
) -> User:
    """Проверяет учётные данные пользователя."""

    user = db.query(User).filter(User.email == email).first()

    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный email или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ваш аккаунт заблокирован",
        )

    return user


def create_user_token(user: User) -> Token:
    """Создаёт JWT-токен и возвращает данные пользователя."""

    token = create_access_token({
        "sub": str(user.id),
        "role": user.role,
    })

    return Token(
        access_token=token,
        user=UserRead.model_validate(user),
    )


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: UserCreate,
    db: Session = Depends(get_db),
):
    """Регистрация нового покупателя."""

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role="customer",
    )

    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким email уже зарегистрирован",
        )

    db.refresh(user)
    return user


@router.post("/login", response_model=Token)
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """
    Авторизация через OAuth2.
    В поле username необходимо передавать email.
    """

    user = authenticate_user(
        email=form.username,
        password=form.password,
        db=db,
    )

    return create_user_token(user)


@router.post("/login-json", response_model=Token)
def login_json(
    payload: UserLogin,
    db: Session = Depends(get_db),
):
    """Авторизация через JSON."""

    user = authenticate_user(
        email=payload.email,
        password=payload.password,
        db=db,
    )

    return create_user_token(user)


@router.get("/me", response_model=UserRead)
def me(
    current_user: User = Depends(get_current_user),
):
    """Возвращает данные авторизованного пользователя."""

    return current_user
