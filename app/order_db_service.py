# app/order_db_service.py
# 장바구니 내용을 DB의 Order / OrderItem / Payment 테이블에 저장하는 서비스입니다.

from datetime import datetime
from sqlalchemy.orm import Session
from app.models import Menu, Order, OrderItem, Payment


def save_order(
    db: Session,
    user_id: int,
    cart: list,
    payment_method: str = "card",
) -> dict:
    """
    장바구니(cart) 내용을 Order → OrderItem → Payment 순서로 DB에 저장합니다.

    cart 형식:
    [
        {
            "menu_id": 1,
            "menu_name": "아메리카노",
            "temperature": "ice",
            "quantity": 2,
            "option_note": "샷 추가",
            "price": 4500,
        },
        ...
    ]
    """
    if not cart:
        return {"ok": False, "message": "장바구니가 비어 있습니다."}

    # ── 총 금액 계산 ──────────────────────────────────────────
    total_price = sum(item["price"] * item["quantity"] for item in cart)

    # ── Order 생성 ────────────────────────────────────────────
    order = Order(
        user_id     = user_id,
        total_price = total_price,
        status      = "pending",
    )
    db.add(order)
    db.flush()  # order.id를 얻기 위해 flush (commit 전)

    # ── OrderItem 생성 ────────────────────────────────────────
    for item in cart:
        # menu_id가 없으면 이름으로 조회
        menu_id = item.get("menu_id")
        if not menu_id:
            menu = db.query(Menu).filter(Menu.name == item.get("menu_name")).first()
            menu_id = menu.id if menu else None

        order_item = OrderItem(
            order_id    = order.id,
            menu_id     = menu_id,
            quantity    = item.get("quantity", 1),
            temperature = item.get("temperature", "ice"),
            option_note = item.get("option_note", ""),
            unit_price  = item.get("price", 0),
        )
        db.add(order_item)

    # ── Payment 생성 ──────────────────────────────────────────
    payment = Payment(
        order_id       = order.id,
        amount         = total_price,
        method         = payment_method,
        status         = "success",
        transaction_id = f"DEMO-{order.id}-{int(datetime.utcnow().timestamp())}",
    )
    db.add(payment)

    # ── Order 상태 업데이트 ───────────────────────────────────
    order.status = "paid"
    db.commit()
    db.refresh(order)

    return {
        "ok":       True,
        "order_id": order.id,
        "total":    total_price,
        "method":   payment_method,
        "message":  f"주문이 완료되었습니다. (주문번호: {order.id})",
    }


def get_order_history(db: Session, user_id: int) -> list:
    """사용자의 주문 내역을 최신순으로 반환합니다."""
    orders = (
        db.query(Order)
        .filter(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
        .all()
    )
    result = []
    for order in orders:
        result.append({
            "order_id":   order.id,
            "total":      order.total_price,
            "status":     order.status,
            "created_at": order.created_at.strftime("%Y-%m-%d %H:%M"),
            "items": [
                {
                    "menu_name":   item.menu.name if item.menu else "알 수 없음",
                    "quantity":    item.quantity,
                    "temperature": item.temperature,
                    "option_note": item.option_note,
                    "unit_price":  item.unit_price,
                }
                for item in order.items
            ],
        })
    return result