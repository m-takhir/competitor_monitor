"""
Сервис для работы с историей запросов
"""

import json
import uuid
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any
from threading import Lock

from backend.config import settings
from backend.models.schemas import HistoryItem

logger = logging.getLogger("competitor_monitor.history")

# Глобальная блокировка (защита от гонок записи)
_lock = Lock()


class HistoryService:
    """Управление историей запросов"""

    def __init__(self):
        logger.info("=" * 50)
        logger.info("Инициализация History сервиса")

        # Абсолютный путь (фикс проблемы с разными cwd)
        self.history_file = Path(settings.history_file).resolve()
        self.max_items = settings.max_history_items

        # Папка для хранения полных результатов
        self.results_dir = self.history_file.parent / "results"
        self.results_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"  Файл истории: {self.history_file}")
        logger.info(f"  Папка результатов: {self.results_dir}")
        logger.info(f"  Макс. записей: {self.max_items}")

        self._ensure_file_exists()

        history = self._load_history()
        logger.info(f"  Текущих записей: {len(history)}")
        logger.info("History сервис инициализирован ✓")
        logger.info("=" * 50)

    def _ensure_file_exists(self):
        """Создать файл истории если его нет"""
        if not self.history_file.exists():
            logger.info(f"📁 Создание файла истории: {self.history_file}")
            self.history_file.write_text("[]", encoding="utf-8")

    def _load_history(self) -> List[dict]:
        """Загрузить историю из файла"""
        try:
            content = self.history_file.read_text(encoding="utf-8")
            return json.loads(content)
        except Exception:
            logger.exception("Ошибка загрузки истории")
            return []

    def _save_history(self, history: List[dict]):
        """Сохранить историю в файл"""
        self.history_file.write_text(
            json.dumps(history, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def _save_result(self, item_id: str, result: Dict[str, Any]) -> str:
        """Сохранить полный результат в отдельный файл"""
        result_path = self.results_dir / f"{item_id}.json"

        try:
            result_path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8"
            )
        except Exception:
            logger.exception("Ошибка сохранения результата")

        return str(result_path)

    def _load_result(self, result_path: str) -> Dict[str, Any]:
        """Загрузить полный результат"""
        try:
            path = Path(result_path)
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            logger.exception("Ошибка загрузки результата")

        return {}

    def add_entry(
        self,
        request_type: str,
        request_summary: str,
        response_summary: str,
        result: Optional[Dict[str, Any]] = None
    ) -> HistoryItem:
        """Добавить запись в историю"""

        logger.info("📝 Добавление записи в историю")
        logger.info(f"  Тип: {request_type}")

        item_id = str(uuid.uuid4())

        result_path = None
        if result:
            result_path = self._save_result(item_id, result)

        item = {
            "id": item_id,
            "timestamp": datetime.now().isoformat(),
            "request_type": request_type,
            "request_summary": request_summary[:200],
            "response_summary": response_summary[:500],
            "result_path": result_path  # 👈 ссылка на полный результат
        }

        with _lock:
            history = self._load_history()

            history.insert(0, item)
            old_count = len(history)

            # ограничение размера истории
            history = history[:self.max_items]

            if old_count > len(history):
                logger.info(f"🗑️ Удалено старых записей: {old_count - len(history)}")

            self._save_history(history)

        logger.info(f"✓ Запись добавлена (ID: {item_id[:8]}...)")

        return HistoryItem(**item)

    def get_history(self, with_results: bool = False) -> List[HistoryItem]:
        """Получить историю"""

        history = self._load_history()

        if with_results:
            for item in history:
                if item.get("result_path"):
                    item["result"] = self._load_result(item["result_path"])

        return [HistoryItem(**item) for item in history]

    def get_entry(self, item_id: str) -> Optional[Dict[str, Any]]:
        """Получить одну запись с полным результатом"""

        history = self._load_history()

        for item in history:
            if item["id"] == item_id:
                if item.get("result_path"):
                    item["result"] = self._load_result(item["result_path"])
                return item

        return None

    def clear_history(self):
        """Очистить историю"""
        with _lock:
            self._save_history([])

        logger.info("🗑️ История очищена")


# Глобальный экземпляр
history_service = HistoryService()