from sqlalchemy import create_engine, select, inspect
from sqlalchemy.orm import sessionmaker
from src.db import Base
import pytest
import json
import pytest_html
import copy
import textwrap
import html

# ========== テスト共通ヘルパー関数 ==========
def override_session_factory():
    """
    テスト用のDBセッションファクトリをオーバーライドする
    """
    TEST_DATABASE_URL = "sqlite:///./tests/test.db"
    engine = create_engine(
        url=TEST_DATABASE_URL, echo=False, connect_args={"check_same_thread": False}
    )
    SessionLocal = sessionmaker(
        autocommit=False, autoflush=True, expire_on_commit=False, bind=engine
    )
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()



def record_db_state_before_action(request, *models):
    """
    API実行前のDB状態を取得し、レポートに追加するヘルパー。
    :param request: pytestのrequestフィクスチャ
    :param models: 状態を記録したいSQLAlchemyモデルクラス（可変長引数で複数テーブルに対応）
    """
    report_data = []
    db_session = next(override_session_factory())
    try:
        for model in models:
            # モデルが有効か確認
            if not inspect(model, raiseerr=False):
                continue
            items = db_session.scalars(select(model)).all()
            report_data.append({'model': model, 'before_table': items})
    finally:
        db_session.close()

    if report_data:
        add_table_report(request, report_data)

def record_api_details(request: dict, response):
    """
    APIのrequest/responseを標準出力にprintするヘルパー。
    pytestがキャプチャしてレポートに含める。
    :param request: APIリクエスト情報 (url, jsonなどを含む辞書)
    :param response: APIレスポンスオブジェクト
    """
    print("\n--- API Request ---")
    print(f"Method: {response.request.method}")
    print(f"URL: {response.request.url}")
    request_body = request.get("json")
    if request_body:
        print("Body:")
        print(json.dumps(request_body, indent=2, ensure_ascii=False))

    print("\n--- API Response ---")
    print(f"Status Code: {response.status_code}")
    try:
        response_body = response.json()
        print("Body:")
        print(json.dumps(response_body, indent=2, ensure_ascii=False))
    except json.JSONDecodeError:
        print("Body:")
        print(response.text)
    print("--------------------")


def add_table_report(request, report_data: list[dict]):
    """テストレポート用に、itemオブジェクトにDBの状態を記録するヘルパー。"""
    # deepcopyを使って元のデータを保護
    copied_data = copy.deepcopy(report_data)
    setattr(request.node, "_db_report_data", copied_data)



def render_db_table(title: str, items: list, model) -> str:
    """
    指定されたモデルのカラム情報を元に汎用的なHTMLテーブルを生成する
    """
    if not items and not model:
        return f"<div><b>{title}</b>: No data or model provided.</div>"

    # モデルのテーブル定義からヘッダーを取得
    headers = [c.name for c in model.__table__.columns]

    html = f"""
    <div><b>{title}</b>
    <table border="1" style="border-collapse:collapse; margin-bottom:10px;">
        <thead>
            <tr>{''.join(f'<th>{h}</th>' for h in headers)}</tr>
        </thead>
        <tbody>
    """
    if not items:
        html += f"<tr><td colspan='{len(headers)}'>No data available</td></tr>"
    else:
        for item in items:
            html += "<tr>"
            for header in headers:
                # getattrで安全に値を取得
                html += f"<td>{getattr(item, header, '')}</td>"
            html += "</tr>"
    html += """
        </tbody>
    </table>
    </div>
    """
    return html



# ========== pytestフック関数 (see: https://pytest-html.readthedocs.io/en/latest/user_guide.html) ==========
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """
    pytest-html により提供される、各テスト終了時に実行されるフック関数。
    item: テストオブジェクト
    """
    # 汎用的すぎてわかりずらい引数名のため命名変数に格納(引数名自体は変更できない)
    test_item = item

    # 他のフック関数の実行
    outcome = yield
    report = outcome.get_result()

    # テストの説明を取得してレポートobjに格納 (これだけではレポートに追加されない。 `pytest_html_results_table_row` で取得し設定する必要がある。)
    doc = test_item.function.__doc__
    if doc:
        # docstringのインデントを解除し、改行を<br>に変換
        # <pre>タグで囲むことで、インデントや改行をそのままHTMLレポートに表示する
        dedented_doc = textwrap.dedent(doc).strip()
        escaped_doc = html.escape(dedented_doc)
        report.description = f'<pre style="margin: 0; font-family: inherit; white-space: pre-wrap; word-wrap: break-word; pointer-events: none;">{escaped_doc}</pre>'
    else:
        report.description = ""

    extras = getattr(report, "extra", [])

    html_parts = []

    # MEMO: report.sections の代わりに、テストオブジェクトに直接格納したデータを参照する。
    # 格納処理は test_item.py にて #record_db_state_before_action -> #add_table_report で行なっている。
    # pytest が提供する request.node.add_report_section により report.sections に動的なデータを載せる方針でも実装してみたが pytest-html が内部的に String.replace を呼び出しているようでobjを渡すとエラーが発生する -> 無理やりこの形で渡そうとすると煩雑になるため、report.sections は使用しない
    if report.when == "call" and hasattr(test_item, "_db_report_data"):
        try:
            # テストオブジェクトからデータを取得
            data = getattr(test_item, "_db_report_data")
            for info in data:
                model = info['model']
                before_items = info['before_table']

                # (Before) 受け取った Before テーブルデータをHTML化
                html_parts.append(render_db_table(f"{model.__name__} (Before)", before_items, model))

                # (After) テーブルからデータを取得してHTML化
                db_session = next(override_session_factory())
                try:
                    after_items = db_session.scalars(select(model)).all()
                    html_parts.append(render_db_table(f"{model.__name__} (After)", after_items, model))
                finally:
                    if db_session.is_active:
                        db_session.close()

        except Exception as e:
            html_parts.append(f"<div style='color:red;'>DBレポート生成エラー: {e}</div>")

    final_db_html = "".join(html_parts)
    if final_db_html:
        extras.append(pytest_html.extras.html(final_db_html))

    # MEMO: レポートのカラムにテーブルを表示したい場合 (これだけではレポートに追加されない。 `pytest_html_results_table_row` で取得し設定する必要がある。)
    # report.db_html = f"<td>{final_db_html}</td>"

    # report.extras へ追加することで、HTMLレポート内の各テストごとの折り畳まれた領域に表示される
    report.extras = extras

def pytest_html_report_title(report):
    report.title = 'バックエンドテスト結果'

def pytest_html_results_table_header(cells):
    cells.insert(2, "<th>Description</th>")
    cells.pop()  # 末尾の "Links" 列を削除
    # cells.insert(3, "<th>DB State (Before / After)</th>")

def pytest_html_results_table_row(report, cells):
    cells.insert(2, f"<td>{report.description}</td>")
    cells.pop()  # 末尾の "Links" 列を削除
    # db_html = getattr(report, "db_html", "<td></td>")
    # cells.insert(3, db_html)
