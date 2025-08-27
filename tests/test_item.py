from starlette.testclient import TestClient
from src.main import app
from fastapi import status
from tests.conftest import override_session_factory, record_db_state_before_action, record_api_details
from src.db import session_factory, Base
from src.models.item import Item
from sqlalchemy import select
import pytest

client = TestClient(app)
app.dependency_overrides[session_factory] = override_session_factory

# ========== 共通フィクスチャ ==========

@pytest.fixture(autouse=True)
def clean_db():
    """各テストの実行前に全テーブルをクリーンアップするフィクスチャ"""
    session = next(override_session_factory())
    try:
        # 全テーブルデータを削除
        for tbl in Base.metadata.tables.values():
            session.execute(tbl.delete())
        session.commit()
    finally:
        session.close()

# ========== テストクラス ==========

class TestItem:
    # --- Create系テスト ---

    def test_アイテム作成_正常系(self, request):
        """
        アイテム作成の正常系テスト
        OK条件:
            1. レスポンスのステータスコードが200であること
            2. レスポンスのJSONデータに新しいアイテムの情報が含まれていること
            3. DBに新しいアイテムが正しく保存されていること
        """
        # API実行前のDB状態を記録
        record_db_state_before_action(request, Item)
        # APIリクエスト情報を準備
        api_request = {
            "url": "/items",
            "json": {"name": "テストアイテム", "description": "テスト説明"}
        }
        response = client.post(**api_request)

        # APIのreq/resを記録
        record_api_details(api_request, response)

        # レスポンスの検証
        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert response_data["name"] == "テストアイテム"

        # DBの状態を検証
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

        api_request_1 = {"url": "/items", "json": {"description": "説明のみ"}}
        response_1 = client.post(**api_request_1)
        record_api_details(api_request_1, response_1)
        assert response_1.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

        api_request_2 = {"url": "/items", "json": {"name": "名前のみ"}}
        response_2 = client.post(**api_request_2)
        record_api_details(api_request_2, response_2)
        assert response_2.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_アイテム作成_異常系_不正なデータ型(self, request):
        """アイテム作成時に不正なデータ型を送信した場合のテスト"""
        record_db_state_before_action(request, Item)

        api_request_1 = {"url": "/items", "json": {"name": 123, "description": "説明"}}
        response_1 = client.post(**api_request_1)
        record_api_details(api_request_1, response_1)
        assert response_1.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

        api_request_2 = {"url": "/items", "json": {"name": "名前", "description": None}}
        response_2 = client.post(**api_request_2)
        record_api_details(api_request_2, response_2)
        assert response_2.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_複数アイテム作成_正常系(self, request):
        """複数アイテム作成の正常系テスト"""
        record_db_state_before_action(request, Item)

        api_request = {
            "url": "/item_list",
            "json": [
                {"name": "アイテム1", "description": "説明1"},
                {"name": "アイテム2", "description": "説明2"},
            ]
        }
        response = client.post(**api_request)
        record_api_details(api_request, response)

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

        api_request = {
            "url": "/item_list",
            "json": [
                {"name": "正常アイテム", "description": "説明"},
                {"name": None, "description": "不正アイテム"}
            ]
        }
        response = client.post(**api_request)
        record_api_details(api_request, response)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    # --- Read系テスト ---

    def test_全アイテム取得_正常系(self, request):
        """全アイテム取得の正常系テスト（データありの場合）"""
        client.post("/items", json={"name": "取得テスト1", "description": "説明1"})
        client.post("/items", json={"name": "取得テスト2", "description": "説明2"})

        record_db_state_before_action(request, Item)
        # APIリクエスト情報を準備
        api_request = {
            "url": "/items"
        }
        response = client.get(**api_request)

        # APIのreq/resを記録
        record_api_details(api_request, response)

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert len(response_data) == 2

    def test_全アイテム取得_正常系_データなし(self, request):
        """全アイテム取得の正常系テスト（データなしの場合）"""
        record_db_state_before_action(request, Item)
        api_request = {"url": "/items"}
        response = client.get(**api_request)
        record_api_details(api_request, response)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_特定アイテム取得_正常系(self, request):
        """特定アイテム取得の正常系テスト"""
        create_response = client.post("/items", json={"name": "特定取得テスト", "description": "特定説明"})
        item_id = create_response.json()["id"]

        record_db_state_before_action(request, Item)
        api_request = {"url": f"/items/{item_id}"}
        response = client.get(**api_request)
        record_api_details(api_request, response)

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert response_data["name"] == "特定取得テスト"

    def test_特定アイテム取得_異常系_存在しないID(self, request):
        """存在しないIDでアイテム取得を試行した場合のテスト"""
        # 事前にダミーデータを1件登録
        client.post("/items", json={"name": "ダミーデータ", "description": "他のアイテム"})

        record_db_state_before_action(request, Item)
        api_request = {"url": "/items/99999"}
        response = client.get(**api_request)
        record_api_details(api_request, response)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json()["detail"] == "Item not found"


    # --- Update系テスト ---

    def test_アイテム更新_正常系(self, request):
        """アイテム更新の正常系テスト"""
        create_response = client.post("/items", json={"name": "更新前", "description": "更新前"})
        item_id = create_response.json()["id"]

        record_db_state_before_action(request, Item)
        api_request = {
            "url": f"/items/{item_id}",
            "json": {"name": "更新後", "description": "更新後"}
        }
        response = client.put(**api_request)
        record_api_details(api_request, response)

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
        api_request = {
            "url": "/items/99999",
            "json": {"name": "存在しない", "description": "存在しない"}
        }
        response = client.put(**api_request)
        record_api_details(api_request, response)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json()["detail"] == "Item not found"
