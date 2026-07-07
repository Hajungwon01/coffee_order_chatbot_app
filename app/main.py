"""FastAPI 메인 앱 — 기존 database.py / security.py / schemas.py 활용 버전"""
import os
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path
from sqlalchemy.orm import Session

# 기존 앱 모듈
from app.schemas import ChatRequest, CartAddRequest
from app.menu_data import TASTE_KEYWORDS
from app.order_service import CART, add_to_cart, cart_total, clear_cart, extract_quantity, extract_temperature, find_menus
from app.torch_model import predict_intent
from app.openai_service import generate_chat_answer, is_openai_ready
from app.order_db_service import save_order
from app.init_menu import init_menu_data

# 기존 인증 모듈 그대로 활용
from app.database import Base, engine, get_db
from app.models import User, Board, Menu, Order, OrderItem, Payment
from app.security import hash_password, verify_password, create_access_token, get_current_user
from app.schemas import UserCreate, TokenResponse, UserLogin

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="Coffee Order AI Chatbot",
    description="FastAPI + OpenAI + PyTorch 커피 주문 챗봇",
    version="2.0.0",
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# ── 앱 시작 시 DB 테이블 생성 ────────────────────────────────
@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    init_menu_data()  # ← 메뉴 데이터 자동 초기화

# ── 페이지 라우터 ─────────────────────────────────────────────

@app.get("/")
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.get("/signup")
def signup_page(request: Request):
    return templates.TemplateResponse("signup.html", {"request": request})


@app.get("/main")
def main_page(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "app_title": "Coffee Order AI"})


# ── 인증 API ─────────────────────────────────────────────────

ADMIN_SECRET_CODE = os.getenv("ADMIN_SECRET_CODE", "coffee-admin-2024")

@app.post("/api/signup", response_model=TokenResponse)
def signup(body: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=400, detail="이미 사용 중인 사용자 이름입니다.")

    # ✅ admin_code None 체크 추가
    is_admin = bool(body.admin_code and body.admin_code == ADMIN_SECRET_CODE)

    user = User(
        username      = body.username,
        name          = body.name,
        password_hash = hash_password(body.password),
        is_admin      = is_admin,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # ✅ return 추가
    token = create_access_token({"sub": user.username, "user_id": user.id})
    return TokenResponse(access_token=token)

@app.post("/api/login", response_model=TokenResponse)
def login(body: UserLogin, db: Session = Depends(get_db)):
    """로그인 후 JWT 토큰을 반환합니다."""
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="사용자 이름 또는 비밀번호가 올바르지 않습니다.")

    token = create_access_token({"sub": user.username, "user_id": user.id})
    return TokenResponse(access_token=token, username=user.username)


@app.get("/api/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "username": current_user.username,
        "name":     current_user.name,
        "is_admin": current_user.is_admin,  # ← 추가
    }

# ── 기존 API (JWT 인증 필요) ──────────────────────────────────

@app.get("/api/health")
def health():
    return {"status": "ok", "openai_ready": is_openai_ready()}


@app.get("/api/menu")
def menu(_: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    menus = db.query(Menu).filter(Menu.is_active == True).all()
    menu_list = [
        {
            "id":          m.id,
            "name":        m.name,
            "category":    m.category,
            "price":       m.price,
            "description": m.description,
            "image_url":   m.image_url,
            "is_hot":      m.is_hot,
            "is_ice":      m.is_ice,
        }
        for m in menus
    ]
    return {"menus": menu_list, "taste_keywords": TASTE_KEYWORDS}


@app.post("/api/chat")
def chat(request_data: ChatRequest, _: dict = Depends(get_current_user)):
    message = request_data.message
    intent, confidence = predict_intent(message)
    recommendations = find_menus(message, top_k=request_data.top_k)
    temperature = extract_temperature(message)
    quantity = extract_quantity(message)
    system_context = (
        f"예측 의도: {intent}\n"
        f"신뢰도: {confidence:.2f}\n"
        f"추천 메뉴: {', '.join(m['name'] for m in recommendations)}\n"
        f"온도 옵션: {temperature}\n"
        f"수량: {quantity}\n"
        f"장바구니 합계: {cart_total()}원"
    )
    ai_message = generate_chat_answer(message, system_context)
    if intent == "order" and recommendations:
        ai_message += f"\n\n'{recommendations[0]['name']}' 메뉴를 장바구니에 담으려면 추천 카드의 담기 버튼을 눌러주세요."
    return {
        "message": ai_message,
        "intent": intent,
        "confidence": round(confidence, 3),
        "recommendations": recommendations,
        "temperature": temperature,
        "quantity": quantity,
        "cart": CART,
        "total": cart_total(),
    }


@app.post("/api/cart/add")
def cart_add(request_data: CartAddRequest, _: dict = Depends(get_current_user)):
    return JSONResponse(add_to_cart(request_data.menu_id, request_data.temperature, request_data.quantity, request_data.option_note))


@app.get("/api/cart")
def cart_get(_: dict = Depends(get_current_user)):
    return {"cart": CART, "total": cart_total()}


@app.post("/api/cart/clear")
def cart_clear(_: dict = Depends(get_current_user)):
    clear_cart()
    return {"ok": True, "cart": CART, "total": cart_total()}


@app.post("/api/checkout")
def checkout(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not CART:
        return {"ok": False, "message": "장바구니가 비어 있습니다."}

    # DB에 주문 + 결제 저장
    result = save_order(
        db=db,
        user_id=current_user.id,
        cart=CART,
        payment_method="card",
    )

    if result["ok"]:
        clear_cart()  # 결제 완료 후 장바구니 비우기

    return result

# ── 회원정보 수정 / 탈퇴 ─────────────────────────────────────

from app.schemas import UserUpdate   # schemas.py에 UserUpdate 추가 필요 (아래 참고)

@app.put("/api/me")
def update_me(
    body: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """회원정보를 수정합니다. (이름 / 비밀번호 변경)"""
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")

    if body.name:
        user.name = body.name
    if body.password:
        user.password_hash = hash_password(body.password)

    db.commit()
    db.refresh(user)
    return {"ok": True, "message": "회원정보가 수정되었습니다.", "username": user.username, "name": user.name}


@app.delete("/api/me")
def delete_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """회원 탈퇴합니다."""
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")

    db.delete(user)
    db.commit()
    return {"ok": True, "message": "회원 탈퇴가 완료되었습니다."}


# ── 메뉴 추가 / 수정 / 삭제 (관리자 전용) ────────────────────

from app.schemas import MenuCreate, MenuUpdate  # schemas.py에 추가 필요 (아래 참고)

def require_admin(current_user: User = Depends(get_current_user)):
    """관리자 권한을 확인합니다."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="관리자만 접근할 수 있습니다.")
    return current_user


@app.post("/api/admin/menu")
def create_menu(
    body: MenuCreate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """메뉴를 추가합니다. (관리자 전용)"""
    if db.query(Menu).filter(Menu.name == body.name).first():
        raise HTTPException(status_code=400, detail="이미 존재하는 메뉴 이름입니다.")

    menu = Menu(
        name        = body.name,
        category    = body.category,
        price       = body.price,
        description = body.description,
        image_url   = body.image_url,
        is_hot      = body.is_hot,
        is_ice      = body.is_ice,
        is_active   = True,
    )
    db.add(menu)
    db.commit()
    db.refresh(menu)
    return {"ok": True, "message": f"'{menu.name}' 메뉴가 추가되었습니다.", "menu_id": menu.id}


@app.put("/api/admin/menu/{menu_id}")
def update_menu(
    menu_id: int,
    body: MenuUpdate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """메뉴를 수정합니다. (관리자 전용)"""
    menu = db.query(Menu).filter(Menu.id == menu_id).first()
    if not menu:
        raise HTTPException(status_code=404, detail="메뉴를 찾을 수 없습니다.")

    if body.name        is not None: menu.name        = body.name
    if body.category    is not None: menu.category    = body.category
    if body.price       is not None: menu.price       = body.price
    if body.description is not None: menu.description = body.description
    if body.image_url   is not None: menu.image_url   = body.image_url
    if body.is_hot      is not None: menu.is_hot      = body.is_hot
    if body.is_ice      is not None: menu.is_ice      = body.is_ice
    if body.is_active   is not None: menu.is_active   = body.is_active

    db.commit()
    db.refresh(menu)
    return {"ok": True, "message": f"'{menu.name}' 메뉴가 수정되었습니다."}


@app.delete("/api/admin/menu/{menu_id}")
def delete_menu(
    menu_id: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """메뉴를 삭제합니다. (관리자 전용) — 실제 삭제 대신 비활성화 처리합니다."""
    menu = db.query(Menu).filter(Menu.id == menu_id).first()
    if not menu:
        raise HTTPException(status_code=404, detail="메뉴를 찾을 수 없습니다.")

    menu.is_active = False   # 실제 삭제 대신 비활성화 (주문 내역 보존)
    db.commit()
    return {"ok": True, "message": f"'{menu.name}' 메뉴가 비활성화되었습니다."}


# ── 주문 취소 ────────────────────────────────────────────────

@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """주문을 취소합니다."""
    order = db.query(Order).filter(
        Order.id      == order_id,
        Order.user_id == current_user.id,
    ).first()

    if not order:
        raise HTTPException(status_code=404, detail="주문을 찾을 수 없습니다.")
    if order.status == "cancelled":
        raise HTTPException(status_code=400, detail="이미 취소된 주문입니다.")
    if order.status != "paid":
        raise HTTPException(status_code=400, detail="결제 완료된 주문만 취소할 수 있습니다.")

    # 주문 취소
    order.status = "cancelled"

    # 결제 환불 처리
    if order.payment:
        order.payment.status = "refunded"

    db.commit()
    return {"ok": True, "message": f"주문 {order_id}번이 취소되었습니다."}


# ── 주문 내역 조회 ───────────────────────────────────────────

@app.get("/api/orders")
def order_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """로그인한 사용자의 주문 내역을 반환합니다."""
    from app.order_db_service import get_order_history
    return {"orders": get_order_history(db, user_id=current_user.id)}


@app.get("/admin")
def admin_page(request: Request):
    return templates.TemplateResponse("admin.html", {"request": request})

@app.get("/api/admin/menus")
def all_menus(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    menus = db.query(Menu).all()  # 비활성 포함 전체
    return {"menus": [
        {
            "id":          m.id,
            "name":        m.name,
            "category":    m.category,
            "price":       m.price,
            "description": m.description,
            "image_url":   m.image_url,
            "is_hot":      m.is_hot,
            "is_ice":      m.is_ice,
            "is_active":   m.is_active,
        }
        for m in menus
    ]}

@app.get("/api/admin/orders")
def all_orders(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """모든 사용자의 주문 내역을 반환합니다. (관리자 전용)"""
    orders = db.query(Order).order_by(Order.created_at.desc()).all()
    return {"orders": [
        {
            "order_id":   o.id,
            "username":   o.user.username if o.user else "-",
            "total":      o.total_price,
            "status":     o.status,
            "created_at": o.created_at.strftime("%Y-%m-%d %H:%M"),
            "items": [
                {
                    "menu_name":   item.menu.name if item.menu else "알 수 없음",
                    "quantity":    item.quantity,
                    "temperature": item.temperature,
                    "unit_price":  item.unit_price,
                }
                for item in o.items
            ],
        }
        for o in orders
    ]}