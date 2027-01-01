"""Собирает web/data/schedule.json из CSV bonnorange.

  python -m sperrmuell_bonn.build_schedule                 # источники из data/sources.json (скачиваются)
  python -m sperrmuell_bonn.build_schedule --source файл.csv --source https://.../ABFUHRTERMINE2027OpenData.csv

Если данные не изменились (кроме времени сборки), файл не трогаем: в git не появляется лишний коммит.
При ошибке или подозрительно малом результате старый файл НЕ перезаписывается (код выхода 2).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from .opendata import build_schedule

log = logging.getLogger("build_schedule")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCES = ROOT / "data" / "sources.json"
DEFAULT_OUT = ROOT / "web" / "data" / "schedule.json"
USER_AGENT = "bonn-sperrmuell/1.0 (+https://github.com)"
MIN_STREETS = 1000  # в Бонне ~2200 улиц с Sperrmüll; меньше = битый файл


def read_source(src: str, retries: int = 4) -> str | None:
    """Файл или URL -> текст CSV. None, если URL вернул 404 (например, файл следующего года ещё не опубликован)."""
    if not src.startswith(("http://", "https://")):
        return Path(src).read_bytes().decode("utf-8-sig")
    last = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(src, headers={"User-Agent": USER_AGENT}, timeout=120)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.content.decode("utf-8-sig")
        except requests.RequestException as exc:
            last = exc
            log.warning("%s: %s (попытка %d из %d)", src, exc, attempt, retries)
            time.sleep(attempt * 3)
    raise RuntimeError(f"Не удалось скачать {src}: {last}")


def load_sources(args) -> list[tuple[str, bool]]:
    if args.source:
        return [(s, True) for s in args.source]
    entries = json.loads(DEFAULT_SOURCES.read_text(encoding="utf-8"))
    return [(e["url"], not e.get("optional", False)) for e in entries]


def strip_volatile(d: dict) -> dict:
    return {k: v for k, v in d.items() if k != "generated_at"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", action="append", help="путь или URL CSV (можно несколько); по умолчанию data/sources.json")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--min-streets", type=int, default=MIN_STREETS)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    texts = []
    for src, required in load_sources(args):
        try:
            text = read_source(src)
        except (RuntimeError, OSError) as exc:
            log.error("%s", exc)
            return 2
        if text is None:
            level = log.error if required else log.info
            level("%s: файл не найден (404)%s", src, "" if not required else ": обязательный источник")
            if required:
                return 2
            continue
        texts.append((src.rsplit("/", 1)[-1], text))
    if not texts:
        log.error("Нет ни одного источника данных")
        return 2

    try:
        schedule = build_schedule(texts, datetime.now(timezone.utc))
    except ValueError as exc:
        log.error("%s", exc)
        return 2
    if len(schedule["streets"]) < args.min_streets:
        log.error("Улиц всего %d (< %d): файл выглядит битым, расписание НЕ перезаписано", len(schedule["streets"]), args.min_streets)
        return 2

    if args.out.exists():
        try:
            old = json.loads(args.out.read_text(encoding="utf-8"))
            if str(old.get("covered_until") or "") > str(schedule.get("covered_until") or ""):
                log.info("В %s данные новее (до %s): не перезаписываю", args.out, old["covered_until"])
                return 0
            if strip_volatile(old) == strip_volatile(schedule):
                log.info("Данные не изменились: %s не тронут", args.out)
                return 0
        except json.JSONDecodeError:
            pass
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".tmp")
    tmp.write_text(json.dumps(schedule, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(args.out)
    log.info("Записано: %s (улиц %d, календарь до %s)", args.out, len(schedule["streets"]), schedule["covered_until"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
