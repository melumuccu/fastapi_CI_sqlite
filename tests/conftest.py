# tests/conftest.py

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from src.db import Base
import pytest
import pytest_html

# --- DBセッション関連 (変更なし) ---
def override_session_factory():
    TEST_DATABASE_URL = "sqlite:///./tests/test.db"
    engine = create_engine(
        url=TEST_DATABASE_URL, echo=False, connect_args={"check_same_thread": False}
    )
    SessionLocal = sessionmaker(
        autocommit=False, autoflush=True, expire_on_commit=False, bind=engine
    )
    # Note: テストごとにDBを初期化することが推奨されます
    # Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()

# --- HTMLレポート描画関数 (改良) ---
def render_db_table(title: str, items: list, model) -> str:
    """指定されたモデルのカラム情報を元に汎用的なHTMLテーブルを生成する"""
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

# --- Pytestフック関数 (★★修正★★) ---
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    report.description = str(item.function.__doc__)
    extras = getattr(report, "extra", [])
    
    db_html_parts = []

    # 変更点: report.sections の代わりに、itemオブジェクトに直接格納したデータを参照する
    if report.when == "call" and hasattr(item, "_db_report_data"):
        try:
            # itemオブジェクトからデータを取得
            data = getattr(item, "_db_report_data")
            for info in data:
                model = info['model']
                before_items = info['before_table']

                # "Before" テーブルをHTML化
                db_html_parts.append(render_db_table(f"{model.__name__} (Before)", before_items, model))

                # "After" テーブルをDBから取得してHTML化
                db_session = next(override_session_factory())
                try:
                    after_items = db_session.scalars(select(model)).all()
                    db_html_parts.append(render_db_table(f"{model.__name__} (After)", after_items, model))
                finally:
                    if db_session.is_active:
                        db_session.close()
        
        except Exception as e:
            db_html_parts.append(f"<div style='color:red;'>DBレポート生成エラー: {e}</div>")

    final_db_html = "".join(db_html_parts)
    if final_db_html:
        extras.append(pytest_html.extras.html(final_db_html))
    
    report.db_html = f"<td>{final_db_html}</td>"
    report.extras = extras

# --- HTMLレポートのテーブルヘッダーと行 (ヘッダー名を変更) ---
def pytest_html_results_table_header(cells):
    cells.insert(2, "<th>Description</th>")
    # cells.insert(3, "<th>DB State (Before / After)</th>")

def pytest_html_results_table_row(report, cells):
    cells.insert(2, f"<td>{report.description}</td>")
    # db_html = getattr(report, "db_html", "<td></td>")
    # cells.insert(3, db_html)

def pytest_html_report_title(report):
    report.title = 'バックエンドテスト結果'


# def pytest_html_results_summary(prefix, summary, postfix):
#     prefix.extend(["<p>ああああああああああああ</p>"])

