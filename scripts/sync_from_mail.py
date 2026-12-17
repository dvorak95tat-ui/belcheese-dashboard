# -*- coding: utf-8 -*-
"""
Забирает выгрузку 1С из почты и обновляет дашборд «Беловежские сыры».

Что делает:
  1. Подключается к почте по IMAP (Яндекс).
  2. Ищет письма от нужного отправителя с нужной темой и вложением .xls/.xlsx.
  3. Проверяет, что файл — настоящая выгрузка 1С (даты, разделы, ключевые строки).
  4. Не даёт откатить данные назад (сравнивает последнюю дату с текущим файлом).
  5. Кладёт файл на место «Ежедневные данные.xls», делает резервную копию.
  6. Коммитит только этот файл и пушит в GitHub — Streamlit Cloud пересобирается сам.

Запуск:
  python scripts/sync_from_mail.py            # боевой прогон
  python scripts/sync_from_mail.py --check    # проверить почту и показать письма
  python scripts/sync_from_mail.py --dry-run  # всё проверить, но не менять файлы
  python scripts/sync_from_mail.py --file "путь.xls"   # проверить конкретный файл
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import imaplib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from email import message_from_bytes
from email.header import decode_header, make_header
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "Ежедневные данные.xls"
CONFIG_PATH = ROOT / "mail_config.json"
ENV_PATH = ROOT / ".env"
STATE_PATH = ROOT / "data" / "mail_state.json"
BACKUP_DIR = ROOT / "backups"
LOG_DIR = ROOT / "logs"
LOG_PATH = LOG_DIR / "sync_from_mail.log"

DATE_RE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

DEFAULTS = {
    "folder": "INBOX",
    "sender_contains": [],
    "subject_contains": [],
    "attachment_glob": ["*.xls", "*.xlsx"],
    "lookback_days": 7,
    "min_days": 1,
    "git_remote": "origin",
    "git_branch": "main",
    "push": True,
    "allow_rollback": False,
}

# Разделы и строки, без которых выгрузка считается неполной.
REQUIRED = {
    "производство": ["произведено,руб", "сыр,тн"],
    "остатки": ["сыр весовой,тн", "сыр фасованный,тн"],
    "продажи": ["выручка,руб", "сыр,тн"],
    "финансы": ["прибыль от продаж,руб", "рентабельность продаж,%"],
}


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    try:
        print(line)
    except UnicodeEncodeError:
        print(line.encode("utf-8", "replace").decode("utf-8", "replace"))
    LOG_DIR.mkdir(exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def norm(text) -> str:
    s = str(text).replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s).strip().lower().replace("ё", "е").replace(", ", ",")
    return s


def clean_num(v) -> float:
    if pd.isna(v):
        return 0.0
    s = re.sub(r"[^\d,.\-]", "", str(v).replace("\xa0", " "))
    s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def load_env(path: Path = ENV_PATH) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


ENV_CONFIG = {
    "folder": "MAIL_FOLDER",
    "sender_contains": "MAIL_SENDER_CONTAINS",
    "subject_contains": "MAIL_SUBJECT_CONTAINS",
    "attachment_glob": "MAIL_ATTACHMENT_GLOB",
    "lookback_days": "MAIL_LOOKBACK_DAYS",
    "min_days": "MAIL_MIN_DAYS",
    "allow_rollback": "MAIL_ALLOW_ROLLBACK",
}


def load_config() -> dict:
    result = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        result.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")) or {})
    else:
        log("mail_config.json не найден — настройки беру из переменных окружения")

    # Переменные окружения важнее файла (нужно для GitHub Actions).
    for key, env_name in ENV_CONFIG.items():
        raw = os.getenv(env_name, "").strip()
        if not raw:
            continue
        if key in ("sender_contains", "subject_contains", "attachment_glob"):
            result[key] = [part.strip() for part in re.split(r"[;|]", raw) if part.strip()]
        elif key in ("lookback_days", "min_days"):
            result[key] = int(raw)
        elif key == "allow_rollback":
            result[key] = raw.lower() in ("1", "true", "yes", "да")
        else:
            result[key] = raw

    for key in ("sender_contains", "subject_contains", "attachment_glob"):
        value = result.get(key)
        if isinstance(value, str):
            value = [value]
        result[key] = [norm(v) if key != "attachment_glob" else str(v).lower()
                       for v in (value or []) if str(v).strip()]
    return result


def decode_header_value(value) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return str(value)


def imap_since(d: date) -> str:
    return f"{d.day:02d}-{MONTHS_EN[d.month - 1]}-{d.year}"


def connect(cfg: dict) -> imaplib.IMAP4_SSL:
    host = os.getenv("IMAP_HOST", "imap.yandex.ru")
    port = int(os.getenv("IMAP_PORT", "993"))
    user = os.getenv("IMAP_USER", "").strip()
    password = os.getenv("IMAP_PASSWORD", "").strip().replace(" ", "")
    if not user or not password:
        raise RuntimeError(
            "Не заданы IMAP_USER / IMAP_PASSWORD. Заполни .env (см. .env.example) "
            "или переменные окружения."
        )
    conn = imaplib.IMAP4_SSL(host, port, timeout=60)
    conn.login(user, password)
    status, _ = conn.select(f'"{cfg["folder"]}"', readonly=True)
    if status != "OK":
        raise RuntimeError(f"Не удалось открыть папку {cfg['folder']!r}: {status}")
    return conn


def uid_validity(conn: imaplib.IMAP4_SSL) -> int:
    try:
        _, data = conn.response("UIDVALIDITY")
        return int(data[0]) if data and data[0] else 0
    except Exception:
        return 0


def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_PATH)


def header(msg, name: str) -> str:
    return decode_header_value(msg.get(name, ""))


def matches(filters: list[str], value: str) -> bool:
    if not filters:
        return True
    value = norm(value)
    return any(f in value for f in filters)


def has_filters(cfg: dict) -> bool:
    return bool(cfg["sender_contains"] or cfg["subject_contains"])


def fetch_uids(conn, cfg: dict, state: dict) -> list[int]:
    since = datetime.now().date() - timedelta(days=int(cfg["lookback_days"]))
    status, data = conn.uid("search", None, "SINCE", imap_since(since))
    if status != "OK":
        raise RuntimeError(f"Поиск писем не удался: {status}")
    raw = data[0].split() if data and data[0] else []
    uids = sorted(int(x) for x in raw)
    uv = uid_validity(conn)
    last_uid = 0
    if state.get("uidvalidity") == uv and state.get("folder") == cfg["folder"]:
        last_uid = int(state.get("last_uid", 0) or 0)
    return [u for u in uids if u > last_uid]


def candidates(conn, cfg: dict, state: dict, limit: int = 15):
    uids = fetch_uids(conn, cfg, state)
    log(f"Писем к проверке: {len(uids)} (папка {cfg['folder']}, за {cfg['lookback_days']} дн.)")
    result = []
    for uid in reversed(uids[-limit:]):
        status, data = conn.uid(
            "fetch", str(uid),
            "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        if status != "OK" or not data or not isinstance(data[0], tuple):
            continue
        msg = message_from_bytes(data[0][1])
        sender, subject = header(msg, "From"), header(msg, "Subject")
        if not matches(cfg["sender_contains"], sender):
            continue
        if not matches(cfg["subject_contains"], subject):
            continue
        result.append({"uid": uid, "from": sender, "subject": subject,
                       "date": header(msg, "Date")})
    return result


def attachment_parts(msg, patterns: list[str]):
    for part in msg.walk():
        name = part.get_filename()
        if not name:
            continue
        name = decode_header_value(name)
        base = os.path.basename(name).lower()
        if base.startswith("~$"):
            continue
        if any(fnmatch.fnmatch(base, pat) for pat in patterns):
            payload = part.get_payload(decode=True)
            if payload:
                yield name, payload


def inspect_report(path: Path) -> dict:
    """Проверяет, что файл похож на выгрузку 1С, и возвращает её параметры."""
    engine = "xlrd" if path.suffix.lower() == ".xls" else "openpyxl"
    raw = pd.read_excel(path, header=None, engine=engine)
    counts = [sum(bool(DATE_RE.fullmatch(str(c).strip())) for c in raw.iloc[i])
              for i in range(len(raw))]
    hdr = max(range(len(raw)), key=counts.__getitem__) if raw.shape[0] else None
    if hdr is None or counts[hdr] < 1:
        raise ValueError("не найдена строка с датами")

    cols = [j for j, c in enumerate(raw.iloc[hdr]) if DATE_RE.fullmatch(str(c).strip())]
    dates = pd.to_datetime([str(raw.iloc[hdr, j]).strip() for j in cols], format="%d.%m.%Y")

    section = "сырье"
    seen = set()
    totals = {"молоко": 0.0, "сыр": 0.0}
    for i in range(hdr + 1, len(raw)):
        name = norm(raw.iloc[i, 0])
        if not name or name == "nan":
            continue
        if name.startswith("произведено,"):
            section = "производство"
        elif name.startswith("остатки на конец дня"):
            section = "остатки"
        elif name.startswith("продажи,") or name.startswith("выручка"):
            section = "продажи"
        elif name.startswith("рентабельность"):
            section = "финансы"
        seen.add((section, name))
        if name == "молоко: зачетный вес,тн":
            totals["молоко"] += sum(clean_num(raw.iloc[i, j]) for j in cols)
        elif name == "сыр,тн" and section == "производство":
            totals["сыр"] += sum(clean_num(raw.iloc[i, j]) for j in cols)

    missing = [f"{sec}: {met}" for sec, mets in REQUIRED.items()
               for met in mets if (sec, met) not in seen]
    if missing:
        raise ValueError("нет обязательных строк: " + "; ".join(missing))
    if totals["молоко"] <= 0 and totals["сыр"] <= 0:
        raise ValueError("в выгрузке нулевые молоко и выпуск сыра — похоже на пустой шаблон")

    return {
        "dates": dates,
        "first": dates.min().date(),
        "last": dates.max().date(),
        "days": len(dates),
        "milk": totals["молоко"],
        "cheese": totals["сыр"],
    }


def current_last_date() -> date | None:
    if not TARGET.exists():
        return None
    try:
        return inspect_report(TARGET)["last"]
    except Exception as exc:
        log(f"ВНИМАНИЕ: текущий файл не читается ({exc}) — сравнение дат пропущено")
        return None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_PAGER="cat")
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc


def push_pending(cfg: dict) -> None:
    """Досылает коммиты, если прошлый push не удался (например, не было сети)."""
    if not cfg.get("push", True):
        return
    remote, branch = cfg["git_remote"], cfg["git_branch"]
    ahead = git("rev-list", "--count", f"{remote}/{branch}..HEAD", check=False)
    if ahead.returncode != 0:
        return
    count = int((ahead.stdout or "0").strip() or 0)
    if count <= 0:
        return
    proc = git("push", remote, branch, check=False)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().replace("\n", " ")
        raise RuntimeError(f"есть {count} неотправленный коммит, push не удался: {detail}")
    log(f"Досланы коммиты в GitHub: {remote}/{branch}")


def publish(path: Path, report: dict, cfg: dict, dry_run: bool) -> bool:
    """Заменяет файл, делает бэкап, коммитит и пушит. True — если были изменения."""
    new_hash = sha256(path)
    if TARGET.exists() and sha256(TARGET) == new_hash:
        log("Файл в письме совпадает с текущим — обновление не нужно")
        return False

    if dry_run:
        log(f"DRY-RUN: заменил бы {TARGET.name} (данные по {report['last']:%d.%m.%Y})")
        return True

    if TARGET.exists():
        BACKUP_DIR.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        old_last = current_last_date()
        suffix = f"_{old_last:%Y-%m-%d}" if old_last else ""
        backup = BACKUP_DIR / f"{TARGET.stem}{suffix}_{stamp}{TARGET.suffix}"
        shutil.copy2(TARGET, backup)
        log(f"Резервная копия: {backup.relative_to(ROOT)}")

    tmp = TARGET.with_name(TARGET.name + ".tmp")
    shutil.copyfile(path, tmp)
    os.replace(tmp, TARGET)
    log(f"Файл обновлён: данные по {report['last']:%d.%m.%Y}, дней {report['days']}")

    git("add", "--", TARGET.name)
    staged = git("diff", "--cached", "--quiet", "--", TARGET.name, check=False)
    if staged.returncode == 0:
        log("В git нет изменений файла — коммит не нужен")
        return False

    message = f"data: выгрузка 1С по {report['last']:%d.%m.%Y}"
    git("commit", "-m", message, "--", TARGET.name)
    log(f"Коммит: {message}")

    push_pending(cfg)
    log("Отправлено в GitHub — Streamlit Cloud обновится сам за 1–2 минуты")
    return True


def run_check(cfg: dict) -> None:
    conn = connect(cfg)
    try:
        state = load_state()
        found = candidates(conn, cfg, state)
        log(f"Подключение к почте OK. Подходящих писем: {len(found)}")
        if not found:
            print("\nНичего не найдено. Проверь sender_contains / subject_contains в mail_config.json.")
            return
        for item in found:
            print(f"\nUID {item['uid']} | {item['date']}")
            print(f"  От: {item['from']}")
            print(f"  Тема: {item['subject']}")
            status, data = conn.uid("fetch", str(item["uid"]), "(RFC822)")
            if status == "OK" and data and isinstance(data[0], tuple):
                msg = message_from_bytes(data[0][1])
                names = [name for name, _ in attachment_parts(msg, cfg["attachment_glob"])]
                print(f"  Вложения: {', '.join(names) if names else 'нет .xls/.xlsx'}")
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def run_sync(cfg: dict, dry_run: bool) -> int:
    if not has_filters(cfg):
        log("ОШИБКА: в mail_config.json не заданы sender_contains и subject_contains. "
            "Чтобы не схватить чужое письмо, работа остановлена.")
        return 1

    push_pending(cfg)
    conn = connect(cfg)
    try:
        state = load_state()
        found = candidates(conn, cfg, state)
        if not found:
            log("Новых подходящих писем нет")
            return 0

        old_last = current_last_date()
        chosen = None
        for item in found:
            status, data = conn.uid("fetch", str(item["uid"]), "(RFC822)")
            if status != "OK" or not data or not isinstance(data[0], tuple):
                continue
            msg = message_from_bytes(data[0][1])
            best = None
            with tempfile.TemporaryDirectory() as tmpdir:
                for name, payload in attachment_parts(msg, cfg["attachment_glob"]):
                    path = Path(tmpdir) / os.path.basename(name)
                    path.write_bytes(payload)
                    try:
                        report = inspect_report(path)
                    except Exception as exc:
                        log(f"  {name}: не подходит ({exc})")
                        continue
                    if report["days"] < int(cfg["min_days"]):
                        log(f"  {name}: всего {report['days']} дн. (нужно {cfg['min_days']})")
                        continue
                    if old_last and report["last"] < old_last and not cfg["allow_rollback"]:
                        log(f"  {name}: данные по {report['last']:%d.%m.%Y} старше текущих "
                            f"({old_last:%d.%m.%Y}) — пропуск")
                        continue
                    better = (report["last"], report["days"])
                    if best is None or better > (best[1]["last"], best[1]["days"]):
                        if best:
                            best[0].unlink(missing_ok=True)
                        keep = Path(tmpdir) / f"chosen{path.suffix}"
                        shutil.copyfile(path, keep)
                        best = (keep, report, name)
                if best:
                    chosen = {**item, "path": best[0], "report": best[1], "file": best[2]}
                    # TemporaryDirectory удалится, поэтому копируем наружу
                    outside = Path(tempfile.gettempdir()) / f"belcheese_{chosen['uid']}{best[0].suffix}"
                    shutil.copyfile(best[0], outside)
                    chosen["path"] = outside
                    break

        if not chosen:
            log("В найденных письмах нет валидной выгрузки — данные не тронуты")
            return 2

        log(f"Выбрано письмо UID {chosen['uid']} «{chosen['subject']}», "
            f"файл {chosen['file']} (по {chosen['report']['last']:%d.%m.%Y})")
        try:
            changed = publish(chosen["path"], chosen["report"], cfg, dry_run)
        finally:
            chosen["path"].unlink(missing_ok=True)

        if changed and not dry_run:
            state.update({
                "uidvalidity": uid_validity(conn),
                "folder": cfg["folder"],
                "last_uid": chosen["uid"],
                "last_success": datetime.now().isoformat(timespec="seconds"),
                "last_file": chosen["file"],
                "last_subject": chosen["subject"],
                "last_date": f"{chosen['report']['last']:%Y-%m-%d}",
            })
            save_state(state)
        elif dry_run:
            log("DRY-RUN: состояние почты не сохранено")
        return 0
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Обновление дашборда из почты (Яндекс IMAP)")
    parser.add_argument("--check", action="store_true", help="показать подходящие письма и выйти")
    parser.add_argument("--dry-run", action="store_true", help="ничего не менять")
    parser.add_argument("--file", help="проверить локальный .xls/.xlsx")
    args = parser.parse_args()

    load_env()
    try:
        cfg = load_config()
        if args.file:
            report = inspect_report(Path(args.file))
            print(f"Файл подходит: {report['days']} дн., "
                  f"{report['first']:%d.%m.%Y}–{report['last']:%d.%m.%Y}, "
                  f"молоко {report['milk']:.0f} тн, сыр {report['cheese']:.1f} тн")
            return 0
        if args.check:
            run_check(cfg)
            return 0
        return run_sync(cfg, args.dry_run)
    except (RuntimeError, ValueError, OSError) as exc:
        log(f"ОШИБКА: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
