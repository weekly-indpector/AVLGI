"""Database service abstracting local JSON table stores and Amazon DynamoDB."""

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.models.schemas import (
    RECORD_TYPE_ANNOUNCEMENT,
    RECORD_TYPE_EVENT,
    RECORD_TYPE_NOTIFICATION,
)

_LOCK = threading.RLock()


class LocalJsonTableStore:
    """Thread-safe local JSON store mirroring the 3 DynamoDB tables."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.files = {
            "users": self.data_dir / f"{settings.DYNAMODB_USERS_TABLE}.json",
            "wings": self.data_dir / f"{settings.DYNAMODB_WINGS_TABLE}.json",
            "events": self.data_dir / f"{settings.DYNAMODB_EVENTS_TABLE}.json",
        }

    def _read_all(self, table_key: str) -> List[Dict[str, Any]]:
        path = self.files[table_key]
        with _LOCK:
            if not path.exists():
                return []
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, list) else []
            except json.JSONDecodeError:
                return []

    def _write_all(self, table_key: str, items: List[Dict[str, Any]]) -> None:
        path = self.files[table_key]
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(items, indent=2), encoding="utf-8")
            tmp_path.replace(path)

    def get_by_key(self, table_key: str, pk_name: str, pk_value: str) -> Optional[Dict[str, Any]]:
        for item in self._read_all(table_key):
            if item.get(pk_name) == pk_value:
                return dict(item)
        return None

    def find_one(self, table_key: str, field: str, value: Any) -> Optional[Dict[str, Any]]:
        for item in self._read_all(table_key):
            if item.get(field) == value:
                return dict(item)
        return None

    def list_all(self, table_key: str) -> List[Dict[str, Any]]:
        return [dict(item) for item in self._read_all(table_key)]

    def put_item(self, table_key: str, pk_name: str, item: Dict[str, Any]) -> Dict[str, Any]:
        with _LOCK:
            items = self._read_all(table_key)
            pk_val = item[pk_name]
            replaced = False
            for idx, existing in enumerate(items):
                if existing.get(pk_name) == pk_val:
                    items[idx] = dict(item)
                    replaced = True
                    break
            if not replaced:
                items.append(dict(item))
            self._write_all(table_key, items)
            return dict(item)

    def update_item(
        self, table_key: str, pk_name: str, pk_value: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        with _LOCK:
            items = self._read_all(table_key)
            for idx, existing in enumerate(items):
                if existing.get(pk_name) == pk_value:
                    updated = {**existing, **updates}
                    items[idx] = updated
                    self._write_all(table_key, items)
                    return dict(updated)
        return None

    def delete_item(self, table_key: str, pk_name: str, pk_value: str) -> bool:
        with _LOCK:
            items = self._read_all(table_key)
            new_items = [item for item in items if item.get(pk_name) != pk_value]
            if len(new_items) == len(items):
                return False
            self._write_all(table_key, new_items)
            return True

    def batch_put(self, table_key: str, pk_name: str, new_items: List[Dict[str, Any]]) -> None:
        with _LOCK:
            items = self._read_all(table_key)
            index_by_pk = {item.get(pk_name): idx for idx, item in enumerate(items)}
            for entry in new_items:
                pk_val = entry[pk_name]
                if pk_val in index_by_pk:
                    items[index_by_pk[pk_val]] = dict(entry)
                else:
                    index_by_pk[pk_val] = len(items)
                    items.append(dict(entry))
            self._write_all(table_key, items)


class DynamoDBTableStore:
    """Amazon DynamoDB backend using Boto3 for the 3 AVLGI tables."""

    def __init__(self) -> None:
        import boto3
        from boto3.dynamodb.conditions import Key

        self._Key = Key
        self.dynamodb = boto3.resource("dynamodb", region_name=settings.AWS_REGION)
        self.users_table = self.dynamodb.Table(settings.DYNAMODB_USERS_TABLE)
        self.wings_table = self.dynamodb.Table(settings.DYNAMODB_WINGS_TABLE)
        self.events_table = self.dynamodb.Table(settings.DYNAMODB_EVENTS_TABLE)

    def _table(self, table_key: str):
        return {
            "users": self.users_table,
            "wings": self.wings_table,
            "events": self.events_table,
        }[table_key]

    def get_by_key(self, table_key: str, pk_name: str, pk_value: str) -> Optional[Dict[str, Any]]:
        resp = self._table(table_key).get_item(Key={pk_name: pk_value})
        return resp.get("Item")

    def find_one(self, table_key: str, field: str, value: Any) -> Optional[Dict[str, Any]]:
        table = self._table(table_key)
        if table_key == "users" and field == "email":
            resp = table.query(
                IndexName="email-index",
                KeyConditionExpression=self._Key("email").eq(value),
                Limit=1,
            )
            items = resp.get("Items", [])
            return items[0] if items else None
        if table_key == "users" and field == "member_id":
            resp = table.query(
                IndexName="member_id-index",
                KeyConditionExpression=self._Key("member_id").eq(value),
                Limit=1,
            )
            items = resp.get("Items", [])
            return items[0] if items else None
        for item in self.list_all(table_key):
            if item.get(field) == value:
                return item
        return None

    def list_all(self, table_key: str) -> List[Dict[str, Any]]:
        table = self._table(table_key)
        items: List[Dict[str, Any]] = []
        resp = table.scan()
        items.extend(resp.get("Items", []))
        while "LastEvaluatedKey" in resp:
            resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(resp.get("Items", []))
        return items

    def put_item(self, table_key: str, pk_name: str, item: Dict[str, Any]) -> Dict[str, Any]:
        self._table(table_key).put_item(Item=item)
        return dict(item)

    def update_item(
        self, table_key: str, pk_name: str, pk_value: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        if not updates:
            return self.get_by_key(table_key, pk_name, pk_value)
        expr_parts = []
        names: Dict[str, str] = {}
        values: Dict[str, Any] = {}
        for idx, (k, v) in enumerate(updates.items()):
            name_ph = f"#k{idx}"
            val_ph = f":v{idx}"
            names[name_ph] = k
            values[val_ph] = v
            expr_parts.append(f"{name_ph} = {val_ph}")
        resp = self._table(table_key).update_item(
            Key={pk_name: pk_value},
            UpdateExpression="SET " + ", ".join(expr_parts),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
        return resp.get("Attributes")

    def delete_item(self, table_key: str, pk_name: str, pk_value: str) -> bool:
        self._table(table_key).delete_item(Key={pk_name: pk_value})
        return True

    def batch_put(self, table_key: str, pk_name: str, new_items: List[Dict[str, Any]]) -> None:
        table = self._table(table_key)
        with table.batch_writer() as batch:
            for item in new_items:
                batch.put_item(Item=item)


class DatabaseService:
    """Unified repository over the 3 AVLGI tables (Users, Wings, Events)."""

    def __init__(self) -> None:
        self._store: Any = None

    @property
    def store(self):
        if settings.is_aws:
            if not isinstance(self._store, DynamoDBTableStore):
                self._store = DynamoDBTableStore()
        else:
            if not isinstance(self._store, LocalJsonTableStore):
                self._store = LocalJsonTableStore(settings.DATA_DIR)
        return self._store

    # --- AVLGI_Users ---
    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self.store.get_by_key("users", "user_id", user_id)

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        return self.store.find_one("users", "email", email.strip().lower())

    def get_user_by_member_id(self, member_id: str) -> Optional[Dict[str, Any]]:
        return self.store.find_one("users", "member_id", member_id.strip().upper())

    def list_users(self) -> List[Dict[str, Any]]:
        return self.store.list_all("users")

    def put_user(self, user: Dict[str, Any]) -> Dict[str, Any]:
        # Never persist passwords in AVLGI_Users
        sanitized = {k: v for k, v in user.items() if "password" not in k.lower()}
        return self.store.put_item("users", "user_id", sanitized)

    def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        sanitized = {k: v for k, v in updates.items() if "password" not in k.lower()}
        return self.store.update_item("users", "user_id", user_id, sanitized)

    def batch_put_users(self, users: List[Dict[str, Any]]) -> None:
        sanitized = [
            {k: v for k, v in u.items() if "password" not in k.lower()} for u in users
        ]
        self.store.batch_put("users", "user_id", sanitized)

    # --- AVLGI_Wings ---
    def get_wing(self, wing_id: str) -> Optional[Dict[str, Any]]:
        return self.store.get_by_key("wings", "wing_id", wing_id)

    def list_wings(self) -> List[Dict[str, Any]]:
        wings = self.store.list_all("wings")
        return sorted(wings, key=lambda w: w.get("name", ""))

    def put_wing(self, wing: Dict[str, Any]) -> Dict[str, Any]:
        return self.store.put_item("wings", "wing_id", wing)

    def update_wing(self, wing_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self.store.update_item("wings", "wing_id", wing_id, updates)

    def batch_put_wings(self, wings: List[Dict[str, Any]]) -> None:
        self.store.batch_put("wings", "wing_id", wings)

    # --- AVLGI_Events (Events, Notifications, Announcements via record_type) ---
    def get_event_item(self, event_id: str) -> Optional[Dict[str, Any]]:
        return self.store.get_by_key("events", "event_id", event_id)

    def list_events(self) -> List[Dict[str, Any]]:
        items = self.store.list_all("events")
        return [
            item
            for item in items
            if item.get("record_type", RECORD_TYPE_EVENT) == RECORD_TYPE_EVENT
        ]

    def list_notifications(self, recipient_id: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self.store.list_all("events")
        notifs = [
            item
            for item in items
            if item.get("record_type") == RECORD_TYPE_NOTIFICATION
        ]
        if recipient_id:
            notifs = [n for n in notifs if n.get("recipient_id") == recipient_id]
        return sorted(notifs, key=lambda n: n.get("created_at", ""), reverse=True)

    def list_announcements(self) -> List[Dict[str, Any]]:
        items = self.store.list_all("events")
        anns = [
            item
            for item in items
            if item.get("record_type") == RECORD_TYPE_ANNOUNCEMENT
        ]
        return sorted(anns, key=lambda a: a.get("created_at", ""), reverse=True)

    def put_event_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return self.store.put_item("events", "event_id", item)

    def update_event_item(
        self, event_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        return self.store.update_item("events", "event_id", event_id, updates)

    def delete_event_item(self, event_id: str) -> bool:
        return self.store.delete_item("events", "event_id", event_id)

    def batch_put_event_items(self, items: List[Dict[str, Any]]) -> None:
        self.store.batch_put("events", "event_id", items)


db = DatabaseService()
