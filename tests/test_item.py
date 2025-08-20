from starlette.testclient import TestClient
from src.main import app
from fastapi import status
from tests.conftest import override_session_factory
from src.db import session_factory
from src.models.item import Item
from sqlalchemy import select
import pytest
import pytest_html

client = TestClient(app)

app.dependency_overrides[session_factory] = override_session_factory

class TestItem:
    
    # ========== Create系テスト ==========
    
    @pytest.mark.dbinfo("item")
    def test_アイテム作成_正常系(self, extras):
        """アイテム作成の正常系テスト"""
        response = client.post("/items", json={"name": "テストアイテム", "description": "テスト説明"})
    
        assert response.status_code == status.HTTP_200_OK
        
        # レスポンスボディの確認
        response_data = response.json()
        assert response_data["name"] == "テストアイテム"
        assert response_data["description"] == "テスト説明"
        assert "id" in response_data
        assert "created_at" in response_data
        assert "updated_at" in response_data
        
        # データベースに実際にデータが保存されていることを確認
        db_session = next(override_session_factory())
        try:
            created_item = db_session.scalar(select(Item).where(Item.id == response_data["id"]))
            # extras で DB の内容を表示
            # extras.append(pytest_html.extras.html(f"<div>Created Item: {created_item.name}</div>"))
            # extras.append(pytest_html.extras.html(f"<div>Description: {created_item.description}</div>"))
            assert created_item is not None
            assert created_item.name == "テストアイテム"
            assert created_item.description == "テスト説明"
            assert created_item.id == response_data["id"]
        finally:
            db_session.close()
    
    @pytest.mark.dbinfo("item")
    def test_アイテム作成_異常系_必須項目不足(self):
        """アイテム作成時に必須項目が不足している場合のテスト"""
        # nameが不足
        response = client.post("/items", json={"description": "説明のみ"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        
        # descriptionが不足
        response = client.post("/items", json={"name": "名前のみ"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        
        # 両方不足
        response = client.post("/items", json={})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    @pytest.mark.dbinfo("item")
    def test_アイテム作成_異常系_不正なデータ型(self):
        """アイテム作成時に不正なデータ型を送信した場合のテスト"""
        # nameに数値を送信
        response = client.post("/items", json={"name": 123, "description": "説明"})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        
        # descriptionにnullを送信
        response = client.post("/items", json={"name": "名前", "description": None})
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
    @pytest.mark.dbinfo("item")
    def test_複数アイテム作成_正常系(self):
        """複数アイテム作成の正常系テスト"""
        items_data = [
            {"name": "アイテム1", "description": "説明1"},
            {"name": "アイテム2", "description": "説明2"},
            {"name": "アイテム3", "description": "説明3"}
        ]
        
        response = client.post("/item_list", json=items_data)
        assert response.status_code == status.HTTP_200_OK
        
        response_data = response.json()
        assert len(response_data) == 3
        
        # 各アイテムのレスポンス確認
        for i, item in enumerate(response_data):
            assert item["name"] == f"アイテム{i+1}"
            assert item["description"] == f"説明{i+1}"
            assert "id" in item
            assert "created_at" in item
            assert "updated_at" in item
        
        # データベース確認
        db_session = next(override_session_factory())
        try:
            for i, item in enumerate(response_data):
                db_item = db_session.scalar(select(Item).where(Item.id == item["id"]))
                assert db_item is not None
                assert db_item.name == f"アイテム{i+1}"
                assert db_item.description == f"説明{i+1}"
        finally:
            db_session.close()

    @pytest.mark.dbinfo("item")
    def test_複数アイテム作成_異常系(self):
        """複数アイテム作成の異常系テスト"""
        # 空配列
        response = client.post("/item_list", json=[])
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []
        
        # 不正なデータを含む配列
        items_data = [
            {"name": "正常アイテム", "description": "説明"},
            {"name": None, "description": "不正アイテム"}  # nameがnull
        ]
        response = client.post("/item_list", json=items_data)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY






    # ========== Read系テスト ==========
    @pytest.mark.dbinfo("item")
    def test_全アイテム取得_正常系(self):
        """全アイテム取得の正常系テスト（データありの場合）"""
        # まずテストデータを作成
        test_items = [
            {"name": "取得テスト1", "description": "説明1"},
            {"name": "取得テスト2", "description": "説明2"}
        ]
        
        # テストデータ作成
        created_items = []
        for item_data in test_items:
            create_response = client.post("/items", json=item_data)
            created_items.append(create_response.json())
        
        # 全件取得テスト
        response = client.get("/items")
        assert response.status_code == status.HTTP_200_OK
        
        response_data = response.json()
        assert isinstance(response_data, list)
        # 作成したテストデータが含まれていることを確認
        assert len(response_data) >= 2
        
        # 作成したアイテムがレスポンスに含まれていることを確認
        created_ids = [item["id"] for item in created_items]
        response_ids = [item["id"] for item in response_data]
        
        for created_id in created_ids:
            assert created_id in response_ids

    @pytest.mark.dbinfo("item")
    def test_全アイテム取得_正常系_データなし(self):
        """全アイテム取得の正常系テスト（データなしの場合）"""
        # データベースをクリア
        db_session = next(override_session_factory())
        try:
            db_session.query(Item).delete()
            db_session.commit()
        finally:
            db_session.close()
        
        response = client.get("/items")
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    @pytest.mark.dbinfo("item")
    def test_特定アイテム取得_正常系(self):
        """特定アイテム取得の正常系テスト"""
        # テストデータ作成
        create_response = client.post("/items", json={"name": "特定取得テスト", "description": "特定説明"})
        created_item = create_response.json()
        item_id = created_item["id"]
        
        # 特定アイテム取得
        response = client.get(f"/items/{item_id}")
        assert response.status_code == status.HTTP_200_OK
        
        response_data = response.json()
        assert response_data["id"] == item_id
        assert response_data["name"] == "特定取得テスト"
        assert response_data["description"] == "特定説明"
        assert "created_at" in response_data
        assert "updated_at" in response_data

    @pytest.mark.dbinfo("item")
    def test_特定アイテム取得_異常系_存在しないID(self):
        """存在しないIDでアイテム取得を試行した場合のテスト"""
        # 存在しないIDを指定
        non_existent_id = 99999
        response = client.get(f"/items/{non_existent_id}")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        
        response_data = response.json()
        assert "detail" in response_data
        assert response_data["detail"] == "Item not found"

    @pytest.mark.dbinfo("item")
    def test_特定アイテム取得_異常系_不正なID形式(self):
        """不正なID形式でアイテム取得を試行した場合のテスト"""
        # 文字列のIDを指定
        response = client.get("/items/invalid_id")
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        
        # 負の数を指定
        response = client.get("/items/-1")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.dbinfo("item")
    def test_特定アイテム取得_異常系_ゼロID(self):
        """ID=0でアイテム取得を試行した場合のテスト"""
        response = client.get("/items/0")
        assert response.status_code == status.HTTP_404_NOT_FOUND
    





    # ========== Update系テスト ==========
    
    @pytest.mark.dbinfo("item")
    def test_アイテム更新_正常系(self):
        """アイテム更新の正常系テスト"""
        # 1. テスト用のアイテムを作成
        create_response = client.post("/items", json={"name": "更新前アイテム", "description": "更新前説明"})
        assert create_response.status_code == status.HTTP_200_OK
        created_item = create_response.json()
        item_id = created_item["id"]

        # 2. 作成したアイテムを更新
        update_data = {"name": "更新後アイテム", "description": "更新後説明"}
        response = client.put(f"/items/{item_id}", json=update_data)
        
        # 3. レスポンスの検証
        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()
        assert response_data["id"] == item_id
        assert response_data["name"] == "更新後アイテム"
        assert response_data["description"] == "更新後説明"
        # updated_atがcreated_atより後であることを確認
        assert response_data["updated_at"] > response_data["created_at"]

        # 4. データベースの内容を検証
        db_session = next(override_session_factory())
        try:
            updated_item_in_db = db_session.scalar(select(Item).where(Item.id == item_id))
            assert updated_item_in_db is not None
            assert updated_item_in_db.name == "更新後アイテム"
            assert updated_item_in_db.description == "更新後説明"
        finally:
            db_session.close()

    @pytest.mark.dbinfo("item")
    def test_アイテム更新_異常系_存在しないID(self):
        """存在しないIDのアイテムを更新しようとした場合のテスト"""
        non_existent_id = 99999
        update_data = {"name": "存在しないアイテム", "description": "存在しない説明"}
        
        response = client.put(f"/items/{non_existent_id}", json=update_data)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
        response_data = response.json()
        assert "detail" in response_data
        assert response_data["detail"] == "Item not found"






    # ========== テストヘルパー関数 ==========
    
    @pytest.fixture(autouse=True)
    def cleanup_database(self):
        """各テスト実行前後にデータベースをクリーンアップ"""
        # テスト実行前のクリーンアップ
        db_session = next(override_session_factory())
        try:
            db_session.query(Item).delete()
            db_session.commit()
        finally:
            db_session.close()
        
        yield  # テスト実行
        
        # テスト実行後のクリーンアップ
        db_session = next(override_session_factory())
        try:
            db_session.query(Item).delete()
            db_session.commit()
        finally:
            db_session.close()
    
    
    def データベースからアイテム取得(item_id: int) -> Item:
        """テスト用のヘルパー関数：データベースから直接アイテムを取得"""
        db_session = next(override_session_factory())
        try:
            return db_session.scalar(select(Item).where(Item.id == item_id))
        finally:
            db_session.close()
    
    
    def データベースの全アイテム数取得() -> int:
        """テスト用のヘルパー関数：データベース内のアイテム総数を取得"""
        db_session = next(override_session_factory())
        try:
            return db_session.scalar(select(Item).count())
        finally:
            db_session.close()
    