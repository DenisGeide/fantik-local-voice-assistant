import os
import re
import sqlite3
import time
from pathlib import Path

from config import DB_PATH, FILE_INDEX_ROOTS, LARGEST_FILES_ROOT
from runtime_stop import check_stop

ROOTS = tuple(FILE_INDEX_ROOTS)
SKIP_DIRS = {
    "Windows",
    "$Recycle.Bin",
    "System Volume Information",
    "ProgramData",
    "AppData",
    "node_modules",
    ".git",
    "__pycache__",
    "venv",
}
SKIP_DIR_NAMES = {name.lower() for name in SKIP_DIRS}

INSTALL_PATH_HINTS = (
    "program files",
    "program files (x86)",
    "games",
    "steam",
    "steamapps",
    "epic games",
    "battle.net",
    "blizzard",
    "xboxgames",
)

EXECUTABLE_EXTS = {".exe", ".lnk", ".url", ".bat", ".cmd"}
LOW_VALUE_EXTS = {
    ".log",
    ".tmp",
    ".cache",
    ".json",
    ".txt",
    ".py",
    ".pyi",
    ".pyc",
    ".pyd",
    ".md",
}
LOW_VALUE_PATH_HINTS = (
    "site-packages",
    ".vscode",
    "typeshed",
    "pythonembeded",
    "pythonembedded",
    "__pycache__",
    "\\cache\\",
    "/cache/",
)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS files (
            path TEXT PRIMARY KEY,
            name TEXT,
            ext TEXT,
            size INTEGER,
            mtime REAL,
            root TEXT,
            is_dir INTEGER DEFAULT 0
        )
    """)
    cur.execute("PRAGMA table_info(files)")
    columns = {row[1] for row in cur.fetchall()}
    if "is_dir" not in columns:
        cur.execute("ALTER TABLE files ADD COLUMN is_dir INTEGER DEFAULT 0")

    cur.execute("CREATE INDEX IF NOT EXISTS idx_files_name ON files(name)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_files_size ON files(size)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_files_mtime ON files(mtime)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_files_is_dir ON files(is_dir)")
    conn.commit()
    conn.close()

def _upsert_item(cur, path, root, is_dir):
    name = os.path.basename(path.rstrip("\\/")).lower()
    ext = "" if is_dir else Path(name).suffix.lower()
    try:
        st = os.stat(path)
        size = 0 if is_dir else int(st.st_size)
        mtime = float(st.st_mtime)
    except Exception:
        size = 0
        mtime = 0.0

    cur.execute("""
        INSERT OR REPLACE INTO files(path, name, ext, size, mtime, root, is_dir)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (path, name, ext, size, mtime, root, int(is_dir)))

def _prune_dirs(dirs):
    dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIR_NAMES]

def update_file_index(roots=ROOTS, limit=None):
    init_db()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    count = 0
    start = time.time()

    for root in roots:
        check_stop()

        if not os.path.exists(root):
            continue

        for current_root, dirs, files in os.walk(root):
            check_stop()

            _prune_dirs(dirs)

            for dirname in list(dirs):
                try:
                    _upsert_item(cur, os.path.join(current_root, dirname), root, True)
                    count += 1

                    if count % 1000 == 0:
                        conn.commit()
                        print(f"Проиндексировано элементов: {count}")

                    if limit and count >= limit:
                        conn.commit()
                        conn.close()
                        return f"Индекс обновлен частично: {count} элементов."
                except Exception:
                    continue

            for name in files:
                try:
                    path = os.path.join(current_root, name)
                    _upsert_item(cur, path, root, False)

                    count += 1

                    if count % 1000 == 0:
                        conn.commit()
                        print(f"Проиндексировано элементов: {count}")

                    if limit and count >= limit:
                        conn.commit()
                        conn.close()
                        return f"Индекс обновлен частично: {count} элементов."

                except Exception:
                    continue

    conn.commit()
    conn.close()

    return f"Индекс обновлен: {count} элементов за {round(time.time() - start, 1)} сек."

def _tokens(query):
    return [t for t in re.findall(r"[a-zа-я0-9._-]+", query.lower()) if len(t) > 1]

def _db_has_data():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM files")
    count = cur.fetchone()[0]
    conn.close()
    return count > 0

def _rank(path, size, mtime, is_dir, query, tokens):
    name = os.path.basename(path.rstrip("\\/")).lower()
    stem = Path(name).stem.lower()
    path_lower = path.lower()
    query = query.lower().strip()
    score = 0

    if query and (name == query or stem == query):
        score += 220
    if query and query in name:
        score += 120

    matched = sum(1 for token in tokens if token in name or token in path_lower)
    score += matched * 35

    if is_dir:
        score += 90

    ext = Path(name).suffix.lower()
    if ext in EXECUTABLE_EXTS:
        score += 45
    if ext in LOW_VALUE_EXTS:
        score -= 180
    if any(hint in path_lower for hint in LOW_VALUE_PATH_HINTS):
        score -= 130

    if any(hint in path_lower for hint in INSTALL_PATH_HINTS):
        score += 25

    if ext == ".exe" and size > 5 * 1024 * 1024:
        score += 15

    if "desktop" in name or "application" in path_lower:
        score += 25

    return score

def _sort_rows(rows, query, max_results):
    tokens = _tokens(query)
    seen = set()
    ranked = []

    for path, size, mtime, is_dir in rows:
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        score = _rank(path, size, mtime, bool(is_dir), query, tokens)
        ranked.append((score, mtime, path, size, mtime, bool(is_dir)))

    ranked.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [(path, size, mtime, is_dir, score) for score, _, path, size, mtime, is_dir in ranked[:max_results]]

def search_index(query, max_results=20):
    init_db()
    query = query.lower().strip()
    tokens = _tokens(query)

    if not tokens:
        return []

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    where = " AND ".join(["(name LIKE ? OR path LIKE ?)"] * len(tokens))
    params = []
    for token in tokens:
        params.extend([f"%{token}%", f"%{token}%"])

    cur.execute(f"""
        SELECT path, size, mtime, is_dir FROM files
        WHERE {where}
        LIMIT ?
    """, (*params, max(max_results * 8, 80)))
    rows = cur.fetchall()

    if not rows and len(tokens) > 1:
        where = " OR ".join(["(name LIKE ? OR path LIKE ?)"] * len(tokens))
        cur.execute(f"""
            SELECT path, size, mtime, is_dir FROM files
            WHERE {where}
            LIMIT ?
        """, (*params, max(max_results * 8, 80)))
        rows = cur.fetchall()

    conn.close()
    return _sort_rows(rows, query, max_results)

def _live_roots():
    home = Path.home()
    env_roots = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LOCALAPPDATA"),
        os.environ.get("APPDATA"),
        os.environ.get("PUBLIC"),
    ]
    candidates = [
        home / "Desktop",
        home / "Downloads",
        home / "Documents",
        Path("C:/Games"),
        Path("D:/Games"),
        Path("D:/"),
    ]
    candidates.extend(Path(p) for p in env_roots if p)

    result = []
    seen = set()
    for root in candidates:
        try:
            root = Path(root)
            key = os.path.normcase(str(root))
            if key not in seen and root.exists():
                result.append(str(root))
                seen.add(key)
        except Exception:
            continue
    return result

def search_live(query, max_results=20, max_seconds=12):
    tokens = _tokens(query)
    if not tokens:
        return []

    start = time.time()
    rows = []

    for root in _live_roots():
        if time.time() - start > max_seconds:
            break
        check_stop()

        for current_root, dirs, files in os.walk(root):
            if time.time() - start > max_seconds:
                break
            check_stop()
            _prune_dirs(dirs)

            for dirname in dirs:
                path = os.path.join(current_root, dirname)
                haystack = path.lower()
                if all(token in haystack for token in tokens):
                    try:
                        rows.append((path, 0, os.path.getmtime(path), True))
                    except Exception:
                        continue

            for name in files:
                path = os.path.join(current_root, name)
                haystack = path.lower()
                if all(token in haystack for token in tokens):
                    try:
                        st = os.stat(path)
                        rows.append((path, int(st.st_size), float(st.st_mtime), False))
                    except Exception:
                        continue

            if len(rows) >= max_results * 4:
                return _sort_rows(rows, query, max_results)

    return _sort_rows(rows, query, max_results)

def search_files(query, max_results=20):
    rows = search_index(query, max_results=max_results)
    if rows:
        return rows, "индексе"

    rows = search_live(query, max_results=max_results)
    if rows:
        return rows, "быстром поиске"

    return [], "индексе и быстром поиске" if _db_has_data() else "быстром поиске"

def _format_item(path, size, is_dir):
    kind = "папка" if is_dir else "файл"
    if is_dir:
        return f"{kind} — {path}"

    mb = round(size / 1024 / 1024, 2)
    return f"{kind} — {path} ({mb} MB)"

def _display_name(path, query):
    name = os.path.basename(path.rstrip("\\/"))
    if name:
        return name
    return query.strip()

def _friendly_location(path):
    path_text = str(path).replace("\\", "/")
    lower = path_text.lower()

    known_parts = [
        ("downloads", "в Загрузках"),
        ("desktop", "на Рабочем столе"),
        ("documents", "в Документах"),
        ("appdata/roaming", "в AppData Roaming"),
        ("appdata/local", "в AppData Local"),
        ("program files (x86)", "в Program Files x86"),
        ("program files", "в Program Files"),
        ("d:/games", "на диске D в папке Games"),
        ("c:/games", "на диске C в папке Games"),
    ]

    for needle, label in known_parts:
        if needle in lower:
            return label

    drive = Path(path_text).drive
    if drive:
        return f"на диске {drive}"

    return "в найденной папке"

def _print_search_details(query, rows, source):
    print(f"[Поиск файлов] Запрос: {query}. Источник: {source}.")
    for i, (path, size, mtime, is_dir, score) in enumerate(rows[:8], 1):
        print(f"[Поиск файлов] {i}. {_format_item(path, size, is_dir)}")

def find_file_answer(query):
    if not query:
        return "Скажи, что именно искать."

    rows, source = search_files(query)

    if not rows:
        return (
            f"Не нашел '{query}'. Проверил {source}. Если индекс старый, скажи: обнови индекс файлов."
        )

    _print_search_details(query, rows, source)

    path, size, mtime, is_dir, score = rows[0]
    name = _display_name(path, query)
    where = _friendly_location(path)
    return f"Нашел {name} {where}. Подробный путь показал в окне."

def open_found_file(query):
    if not query:
        return "Скажи, что именно открыть."

    rows, source = search_files(query, max_results=1)

    if not rows:
        return f"Не нашел '{query}'. Проверил {source}."

    path = rows[0][0]
    _print_search_details(query, rows, source)

    try:
        os.startfile(path)
    except Exception as e:
        return f"Нашел, но не смог открыть. Ошибка: {e}"

    name = _display_name(path, query)
    return f"Открыл {name}."

def largest_files(root=LARGEST_FILES_ROOT, limit=10):
    init_db()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT path, size FROM files
        WHERE root = ? AND is_dir = 0
        ORDER BY size DESC
        LIMIT ?
    """, (root, limit))

    rows = cur.fetchall()
    conn.close()

    if not rows:
        return f"Нет данных по диску {root}. Скажи: обнови индекс файлов."

    lines = [f"Самые большие файлы на {root}:"]
    for i, (path, size) in enumerate(rows, 1):
        gb = round(size / 1024 / 1024 / 1024, 2)
        mb = round(size / 1024 / 1024, 2)
        value = f"{gb} GB" if gb >= 1 else f"{mb} MB"
        lines.append(f"{i}. {value} — {path}")

    return "\n".join(lines)

def recent_files(limit=10):
    init_db()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT path, mtime FROM files
        WHERE is_dir = 0
        ORDER BY mtime DESC
        LIMIT ?
    """, (limit,))

    rows = cur.fetchall()
    conn.close()

    if not rows:
        return "Нет данных. Скажи: обнови индекс файлов."

    lines = ["Последние измененные файлы:"]
    for i, (path, mtime) in enumerate(rows, 1):
        lines.append(f"{i}. {path}")

    return "\n".join(lines)
