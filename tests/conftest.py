from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from src.db import Base
import pytest
import pytest_html
import datetime
from src.models.item import Item


# @pytest.hookimpl(hookwrapper=True)
# def pytest_runtest_makereport(item, call):
#     outcome = yield
#     report = outcome.get_result()
#     extras = getattr(report, "extra", [])

#     if report.when == "call":
#         # extras.html を使ってHTMLを生成する
#         extras.append(pytest_html.extras.html.p("詳細情報"))

#         # プレーンテキストを追加する例
#         extras.append(extras.text("some string", name="Different title"))

#         # URLを追加する例
#         extras.append(pytest_html.extras.url("https://example.com", name="関連リンク"))

#         # 画像を追加する例 (base64)
#         # image_base64 = "..."
#         # extras.append(pytest_html.extras.image(image_base64, "スクリーンショット"))

#         report.extras = extras
def render_db_table(db_name, items):
    html = f"""
    <div><b>{db_name}</b>
    <table border="1" style="border-collapse:collapse;">
        <thead>
            <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Description</th>
            </tr>
        </thead>
        <tbody>
    """
    for i in items:
        html += f"""
            <tr>
                <td>{i.id}</td>
                <td>{i.name}</td>
                <td>{i.description}</td>
            </tr>
        """
    if not items:
        html += "<tr><td colspan='3'>No data available</td></tr>"
    html += """
        </tbody>
    </table>
    </div>
    """
    return html

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    report.description = str(item.function.__doc__)
    extras = getattr(report, "extra", [])
    db_html = ""

    if report.when == "call":
        db_marker = item.get_closest_marker("dbinfo")
        if db_marker:
            db_names = db_marker.args
            for db_name in db_names:
                if db_name == "item":
                    try:
                        db_session = next(override_session_factory())
                        items = db_session.scalars(select(Item)).all()
                        db_html += render_db_table("item", items)
                    except Exception as e:
                        db_html += f"<div>DB取得エラー: {e}</div>"
                    finally:
                        if 'db_session' in locals() and db_session.is_active:
                            db_session.close()
            if db_html:
                extras.append(pytest_html.extras.html(db_html))
    report.db_html = f"<td>{db_html}</td>"
    report.extras = extras

def pytest_html_results_table_header(cells):
    cells.insert(2, "<th>Description</th>")
    cells.insert(3, "<th>DB</th>")

def pytest_html_results_table_row(report, cells):
    cells.insert(2, f"<td>{report.description}</td>")
    db_html = getattr(report, "db_html", "<td></td>")
    cells.insert(3, db_html)

def override_session_factory():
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

def pytest_html_report_title(report):
    report.title = 'バックエンドテスト結果'


# def pytest_html_results_summary(prefix, summary, postfix):
#     prefix.extend(["<p>ああああああああああああ</p>"])

