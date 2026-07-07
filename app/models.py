# app/models.py
# MySQL 테이블과 매핑되는 SQLAlchemy ORM 모델을 정의합니다.

from datetime import datetime
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, Float, Boolean
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    """회원 테이블"""
    __tablename__ = "users"

    id            = Column(Integer, primary_key=True, index=True)
    username      = Column(String(50), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    name          = Column(String(50), nullable=False)
    created_at    = Column(DateTime, default=datetime.utcnow, nullable=False)
    is_admin = Column(Boolean, default=False, nullable=False)  # 관리자 여부

    posts  = relationship("Board",  back_populates="writer",   cascade="all, delete-orphan")
    orders = relationship("Order",  back_populates="user",     cascade="all, delete-orphan")


class Board(Base):
    """자유게시판 테이블"""
    __tablename__ = "boards"

    id         = Column(Integer, primary_key=True, index=True)
    title      = Column(String(200), nullable=False)
    content    = Column(Text, nullable=False)
    view_count = Column(Integer, default=0, nullable=False)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    writer = relationship("User", back_populates="posts")


class Menu(Base):
    """메뉴 테이블 — menu_data.py의 딕셔너리를 DB로 이관"""
    __tablename__ = "menus"

    id          = Column(Integer, primary_key=True, index=True)
    name        = Column(String(100), unique=True, nullable=False)   # 메뉴 이름
    category    = Column(String(50),  nullable=False)                # 카테고리 (커피/논커피/디저트 등)
    price       = Column(Integer,     nullable=False)                # 가격 (원)
    description = Column(Text,        nullable=True)                 # 메뉴 설명
    image_url   = Column(String(255), nullable=True)                 # 이미지 URL
    is_hot      = Column(Boolean, default=True,  nullable=False)     # 핫 제공 여부
    is_ice      = Column(Boolean, default=True,  nullable=False)     # 아이스 제공 여부
    is_active   = Column(Boolean, default=True,  nullable=False)     # 판매 여부
    created_at  = Column(DateTime, default=datetime.utcnow, nullable=False)

    order_items = relationship("OrderItem", back_populates="menu")


class Order(Base):
    """주문 테이블 — 한 번의 주문 묶음"""
    __tablename__ = "orders"

    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(Integer, ForeignKey("users.id"), nullable=False)
    total_price  = Column(Integer, nullable=False)                   # 총 결제 금액 (원)
    status       = Column(String(20), default="pending", nullable=False)
    # pending(대기) / paid(결제완료) / cancelled(취소)
    created_at   = Column(DateTime, default=datetime.utcnow, nullable=False)

    user     = relationship("User",      back_populates="orders")
    items    = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payment  = relationship("Payment",   back_populates="order", uselist=False)


class OrderItem(Base):
    """주문 상세 테이블 — 주문 안의 개별 메뉴 항목"""
    __tablename__ = "order_items"

    id          = Column(Integer, primary_key=True, index=True)
    order_id    = Column(Integer, ForeignKey("orders.id"),  nullable=False)
    menu_id     = Column(Integer, ForeignKey("menus.id"),   nullable=False)
    quantity    = Column(Integer, default=1, nullable=False)         # 수량
    temperature = Column(String(10), default="ice", nullable=False)  # hot / ice
    option_note = Column(String(200), default="", nullable=True)     # 샷 추가 등 요청사항
    unit_price  = Column(Integer, nullable=False)                    # 주문 당시 단가 (메뉴 가격 변경 대비)

    order = relationship("Order",    back_populates="items")
    menu  = relationship("Menu",     back_populates="order_items")


class Payment(Base):
    """결제 테이블 — 주문 1건당 결제 1건"""
    __tablename__ = "payments"

    id             = Column(Integer, primary_key=True, index=True)
    order_id       = Column(Integer, ForeignKey("orders.id"), unique=True, nullable=False)
    amount         = Column(Integer, nullable=False)                 # 실제 결제 금액
    method         = Column(String(30), default="card", nullable=False)
    # card(카드) / cash(현금) / kakao(카카오페이) / naver(네이버페이)
    status         = Column(String(20), default="success", nullable=False)
    # success(성공) / failed(실패) / refunded(환불)
    transaction_id = Column(String(100), nullable=True)             # PG사 거래 ID (데모면 None)
    paid_at        = Column(DateTime, default=datetime.utcnow, nullable=False)

    order = relationship("Order", back_populates="payment")