from starlette.testclient import TestClient
from src.main import app
from fastapi import status
from tests.conftest import override_session_factory
from src.db import session_factory
from src.models.item import Item
from sqlalchemy import select, inspect
import pytest
import copy

client = TestClient(app)
app.dependency_overrides[session_factory] = override_session_factory

# ========== テストヘルパー関数 ==========

def add_table_report(request, report_data: list[dict]):
    """テストレポート用に、itemオブジェクトにDBの状態を記録するヘルパー。"""
    copied_data = copy.deepcopy(report_data)
    setattr(request.node, "_db_report_data", copied_data)

def record_db_state_before_action(request, *models):
    """
    API実行前のDB状態を取得し、レポートに追加するヘルパー。
    :param request: pytestのrequestフィクスチャ
    :param models: 状態を記録したいSQLAlchemyモデルクラス（可変長引数）
    """
    report_data = []
    db_session = next(override_session_factory())
    try:
        for model in models:
            # inspectを使ってモデルが有効か確認
            if not inspect(model, raiseerr=False):
                continue
            items = db_session.scalars(select(model)).all()
            report_data.append({'model': model, 'before_table': items})
    finally:
        db_session.close()

    if report_data:
        add_table_report(request, report_data)

# ==========共通フィクスチャ==========

@pytest.fixture(autouse=True)
def clean_db():
    """各テストの実行前にDBのItemテーブルをクリーンアップするフィクスチャ"""
    session = next(override_session_factory())
    try:
        session.query(Item).delete()
        session.commit()
    finally:
        session.close()

# ========== テストクラス ==========

class TestItem:
    # ========== Create系テスト ==========

    def test_アイテム作成_正常系(self, request):
        """アイテム作成の正常系テスト"""
        record_db_state_before_action(request, Item)

        response = client.post("/items", json={"name": "テストアイテム", "description": "テスト説明"})

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert response_data["name"] == "テストアイテム"

        db_session = next(override_session_factory())
        try:
            created_item = db_session.scalar(select(Item).where(Item.id == response_data["id"]))
            assert created_item is not None
            assert created_item.name == "テストアイテム"
        finally:
            db_session.close()

    def test_アイテム作成_異常系_必須項目不足(self, request):
        """アイテム作成時に必須項目が不足している場合のテスト"""
        record_db_state_before_action(request, Item)

        response = client.post("/items", json={"description": "説明のみ"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

        response = client.post("/items", json={"name": "名前のみ"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_アイテム作成_異常系_不正なデータ型(self, request):
        """アイテム作成時に不正なデータ型を送信した場合のテスト"""
        record_db_state_before_action(request, Item)

        response = client.post("/items", json={"name": 123, "description": "説明"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

        response = client.post("/items", json={"name": "名前", "description": None})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_複数アイテム作成_正常系(self, request):
        """複数アイテム作成の正常系テスト"""
        record_db_state_before_action(request, Item)

        items_data = [
            {"name": "アイテム1", "description": "説明1"},
            {"name": "アイテム2", "description": "説明2"},
        ]
        response = client.post("/item_list", json=items_data)

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert len(response_data) == 2

        db_session = next(override_session_factory())
        try:
            count = db_session.query(Item).count()
            assert count == 2
        finally:
            db_session.close()

    def test_複数アイテム作成_異常系(self, request):
        """複数アイテム作成の異常系テスト"""
        record_db_state_before_action(request, Item)

        items_data = [
            {"name": "正常アイテム", "description": "説明"},
            {"name": None, "description": "不正アイテム"}
        ]
        response = client.post("/item_list", json=items_data)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    # ========== Read系テスト ==========

    def test_全アイテム取得_正常系(self, request):
        """全アイテム取得の正常系テスト（データありの場合）"""
        client.post("/items", json={"name": "取得テスト1", "description": "説明1"})
        client.post("/items", json={"name": "取得テスト2", "description": "説明2"})

        record_db_state_before_action(request, Item)
        response = client.get("/items")

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert len(response_data) == 2

    def test_全アイテム取得_正常系_データなし(self, request):
        """全アイテム取得の正常系テスト（データなしの場合）"""
        record_db_state_before_action(request, Item)
        response = client.get("/items")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_特定アイテム取得_正常系(self, request):
        """特定アイテム取得の正常系テスト"""
        create_response = client.post("/items", json={"name": "特定取得テスト", "description": "特定説明"})
        item_id = create_response.json()["id"]

        record_db_state_before_action(request, Item)
        response = client.get(f"/items/{item_id}")

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert response_data["name"] == "特定取得テスト"

    def test_特定アイテム取得_異常系_存在しないID(self, request):
        """存在しないIDでアイテム取得を試行した場合のテスト"""
        # 事前にダミーデータを1件登録
        client.post("/items", json={"name": "ダミーデータ", "description": "他のアイテム"})

        record_db_state_before_action(request, Item)
        response = client.get("/items/99999")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json()["detail"] == "Item not found"


    # ========== Update系テスト ==========

    def test_アイテム更新_正常系(self, request):
        """アイテム更新の正常系テスト"""
        create_response = client.post("/items", json={"name": "更新前", "description": "更新前"})
        item_id = create_response.json()["id"]

        record_db_state_before_action(request, Item)
        update_data = {"name": "更新後", "description": "更新後"}
        response = client.put(f"/items/{item_id}", json=update_data)

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["name"] == "更新後"

        db_session = next(override_session_factory())
        try:
            item = db_session.get(Item, item_id)
            assert item.name == "更新後"
        finally:
            db_session.close()

    def test_アイテム更新_異常系_存在しないID(self, request):
        """存在しないIDのアイテムを更新しようとした場合のテスト"""
        # 事前にダミーデータを1件登録
        client.post("/items", json={"name": "ダミーデータ", "description": "他のアイテム"})

        record_db_state_before_action(request, Item)
        update_data = {"name": "存在しない", "description": "存在しない"}
        response = client.put("/items/99999", json=update_data)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json()["detail"] == "Item not found"
