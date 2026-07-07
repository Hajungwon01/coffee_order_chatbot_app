# app/init_menu.py
# menu_data.py의 하드코딩된 메뉴 데이터를 DB에 저장하는 초기화 스크립트입니다.
# 서버 최초 실행 시 자동 호출되거나 python -m app.init_menu 으로 직접 실행합니다.

from app.database import SessionLocal
from app.models import Menu
from app.menu_data import COFFEE_MENU


def init_menu_data() -> None:
    """COFFEE_MENU 딕셔너리를 읽어 menus 테이블에 저장합니다. 이미 있는 메뉴는 건너뜁니다."""
    db = SessionLocal()
    try:
        added = 0
        for item in COFFEE_MENU:
            # 이름 기준으로 중복 체크
            exists = db.query(Menu).filter(Menu.name == item["name"]).first()
            if exists:
                continue

            menu = Menu(
                name        = item["name"],
                category    = item["category"],
                price       = item["price"],
                description = item.get("description", ""),
                image_url   = item.get("image_url", None),
                is_hot      = "hot" in item.get("temperature", []),
                is_ice      = "ice" in item.get("temperature", []),
                is_active   = True,
            )
            db.add(menu)
            added += 1

        db.commit()
        print(f"✅ 메뉴 초기화 완료: {added}개 추가됨")

    except Exception as e:
        db.rollback()
        print(f"❌ 메뉴 초기화 실패: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    init_menu_data()