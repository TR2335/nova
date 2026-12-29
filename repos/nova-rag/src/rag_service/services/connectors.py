"""
Connector implementations for the data middle platform.

Three generic source types are supported out of the box:

- ``database``   — any SQLAlchemy URL (MySQL / PostgreSQL / SQLite ...) + a query
- ``http``       — a JSON list endpoint (optionally paginated)
- ``filesystem`` — a local directory / mounted network drive

Every connector yields ``ConnectorRecord`` objects; the sync task turns them into
``rag_files`` rows and hands them to the normal processing pipeline, so parsing,
chunking, cleaning, ACL and lineage all behave exactly as for uploads.
"""

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from ..config import get_settings
from ..logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class ConnectorRecord:
    """One record pulled from an external source."""

    external_id: str
    title: str
    content: str
    updated_at: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    acl: Optional[Dict[str, Any]] = None
    # Optional raw file to preserve native format (PDF / Word / Excel)
    source_file_path: Optional[str] = None
    content_type: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "external_id": self.external_id,
            "title": self.title,
            "content_length": len(self.content or ""),
            "updated_at": self.updated_at,
            "metadata": self.metadata,
        }


def _record_acl(row: Dict[str, Any], config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Map source-system access rights into the standard ACL metadata.

    Config keys:
    - ``acl_field``: row field containing roles/users, e.g. "access_roles"
    - ``acl_principal_prefix``: prefix to add, e.g. "role:"

    Example::

        {"acl_field": "allowed_roles", "acl_principal_prefix": "role:"}
        row = {"allowed_roles": ["support", "finance"]}
        -> {"principals": ["role:support", "role:finance"], "public": False}
    """
    field = config.get("acl_field")
    if not field or field not in row:
        return None

    value = row.get(field)
    if value in (None, "", [], {}):
        return {"public": False, "principals": []}

    if isinstance(value, str):
        values = [v.strip() for v in value.split(",") if v.strip()]
    elif isinstance(value, (list, tuple, set)):
        values = [str(v).strip() for v in value if str(v).strip()]
    elif isinstance(value, dict):
        values = [str(k) for k, v in value.items() if v]
    else:
        values = [str(value)]

    prefix = config.get("acl_principal_prefix") or ""
    principals = [f"{prefix}{v}" if prefix and not v.startswith(prefix) else v for v in values]

    return {"public": False, "principals": principals}


def _rows_to_records(
    rows: Iterable[Dict[str, Any]],
    config: Dict[str, Any],
) -> List[ConnectorRecord]:
    """Map raw dict rows to records using the configured field names."""
    id_field = config.get("id_field", "id")
    title_field = config.get("title_field", "title")
    content_fields = config.get("content_fields")
    updated_field = config.get("updated_field", "updated_at")

    records: List[ConnectorRecord] = []
    for row in rows:
        if not isinstance(row, dict):
            continue

        external_id = str(row.get(id_field) or row.get("id") or row.get("pk") or "")
        if not external_id:
            # Fall back to a stable hash of the row
            external_id = str(abs(hash(json.dumps(row, sort_keys=True, default=str))))

        if content_fields:
            parts = [f"{f}: {row.get(f)}" for f in content_fields if row.get(f) not in (None, "")]
            content = "\n".join(parts)
        else:
            # Everything that is not the id / title / updated field
            skip = {id_field, title_field, updated_field}
            content = "\n".join(f"{k}: {v}" for k, v in row.items() if k not in skip and v not in (None, ""))

        if not content.strip():
            continue

        updated = row.get(updated_field)
        records.append(
            ConnectorRecord(
                external_id=external_id,
                title=str(row.get(title_field) or external_id),
                content=content,
                updated_at=str(updated) if updated is not None else None,
                metadata={"source_row": {k: v for k, v in list(row.items())[:20]}},
                acl=_record_acl(row, config),
            )
        )
    return records


class BaseConnector:
    """Interface every connector implements."""

    type_name = "base"

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config or {}

    def fetch(self, watermark: Optional[str] = None, limit: int = 500) -> List[ConnectorRecord]:
        raise NotImplementedError


class DatabaseConnector(BaseConnector):
    """Pull rows from any SQLAlchemy-supported database."""

    type_name = "database"

    def fetch(self, watermark: Optional[str] = None, limit: int = 500) -> List[ConnectorRecord]:
        from sqlalchemy import create_engine, text as sa_text

        dsn = self.config.get("dsn")
        query = self.config.get("query")
        if not dsn or not query:
            raise ValueError("database connector requires 'dsn' and 'query'")

        params: Dict[str, Any] = dict(self.config.get("params") or {})
        updated_field = self.config.get("updated_field", "updated_at")

        # Incremental sync: only pull rows newer than the watermark
        if watermark and self.config.get("incremental", True):
            query = f"SELECT * FROM ({query}) AS src WHERE src.{updated_field} > :__watermark"
            params["__watermark"] = watermark

        engine = create_engine(dsn, pool_pre_ping=True)
        try:
            with engine.connect() as conn:
                result = conn.execute(sa_text(query), params)
                rows = [dict(row._mapping) for row in result.fetchmany(limit)]
        finally:
            engine.dispose()

        logger.info(f"[database connector] fetched {len(rows)} rows")
        return _rows_to_records(rows, self.config)


class HttpConnector(BaseConnector):
    """Pull JSON records from an HTTP endpoint."""

    type_name = "http"

    def fetch(self, watermark: Optional[str] = None, limit: int = 500) -> List[ConnectorRecord]:
        import httpx

        url = self.config.get("url")
        if not url:
            raise ValueError("http connector requires 'url'")

        headers = self.config.get("headers") or {}
        params = dict(self.config.get("params") or {})
        updated_field = self.config.get("updated_field", "updated_at")

        if watermark and self.config.get("incremental", True):
            params[self.config.get("watermark_param", "since")] = watermark

        records: List[ConnectorRecord] = []
        page = 1
        page_size = int(self.config.get("page_size", 100))

        with httpx.Client(timeout=float(self.config.get("timeout", 30))) as client:
            while len(records) < limit:
                page_params = dict(params)
                if self.config.get("paginate", False):
                    page_params[self.config.get("page_param", "page")] = page
                    page_params[self.config.get("page_size_param", "page_size")] = page_size

                response = client.get(url, headers=headers, params=page_params)
                response.raise_for_status()
                payload = response.json()

                items = payload
                if isinstance(payload, dict):
                    items = payload.get(self.config.get("items_key", "items")) or payload.get("data") or []

                if not isinstance(items, list) or not items:
                    break

                records.extend(_rows_to_records(items, self.config))

                if not self.config.get("paginate", False) or len(items) < page_size:
                    break
                page += 1

        logger.info(f"[http connector] fetched {len(records)} records")
        return records[:limit]


class FilesystemConnector(BaseConnector):
    """Read text-like files from a local directory or mounted drive.

    Text files are read directly. Binary formats (PDF / Word / Excel) are
    copied verbatim so the existing document loaders can parse them with their
    native parsers.
    """

    type_name = "filesystem"

    def fetch(self, watermark: Optional[str] = None, limit: int = 500) -> List[ConnectorRecord]:
        root = self.config.get("path")
        if not root or not os.path.isdir(root):
            raise ValueError(f"filesystem connector requires an existing 'path' (got: {root!r})")

        extensions = {e.lower() for e in (self.config.get("extensions") or [
            ".txt", ".md", ".csv", ".json", ".html", ".pdf", ".docx", ".xlsx", ".xls"
        ])}
        recursive = bool(self.config.get("recursive", True))

        records: List[ConnectorRecord] = []
        walker = os.walk(root) if recursive else [(root, [], os.listdir(root))]

        for dirpath, _dirnames, filenames in walker:
            for filename in filenames:
                if len(records) >= limit:
                    return records
                ext = os.path.splitext(filename)[1].lower()
                if ext not in extensions:
                    continue

                full_path = os.path.join(dirpath, filename)
                try:
                    mtime = datetime.utcfromtimestamp(os.path.getmtime(full_path))
                except OSError:
                    mtime = None
                if mtime and watermark and self.config.get("incremental", True):
                    if mtime.isoformat() <= watermark:
                        continue

                # Binary documents: keep the original file for the native loader
                if ext in {".pdf", ".docx", ".xlsx", ".xls"}:
                    records.append(
                        ConnectorRecord(
                            external_id=os.path.relpath(full_path, root).replace("\\", "/"),
                            title=filename,
                            content="",  # filled by the native loader after sync
                            updated_at=mtime.isoformat() if mtime else None,
                            metadata={"path": full_path, "native": True},
                            source_file_path=full_path,
                            content_type={
                                ".pdf": "application/pdf",
                                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                ".xls": "application/vnd.ms-excel",
                            }.get(ext, "application/octet-stream"),
                        )
                    )
                    continue

                try:
                    with open(full_path, "r", encoding="utf-8", errors="ignore") as fh:
                        content = fh.read()
                except OSError as exc:
                    logger.warning(f"Skipping {full_path}: {exc}")
                    continue

                if not content.strip():
                    continue

                records.append(
                    ConnectorRecord(
                        external_id=os.path.relpath(full_path, root).replace("\\", "/"),
                        title=filename,
                        content=content,
                        updated_at=mtime.isoformat() if mtime else None,
                        metadata={"path": full_path},
                    )
                )

        logger.info(f"[filesystem connector] fetched {len(records)} files")
        return records


_CONNECTOR_TYPES = {
    "database": DatabaseConnector,
    "http": HttpConnector,
    "filesystem": FilesystemConnector,
}


def get_connector(connector_type: str, config: Dict[str, Any]) -> BaseConnector:
    """Instantiate the connector implementation for ``connector_type``."""
    cls = _CONNECTOR_TYPES.get((connector_type or "").lower())
    if cls is None:
        raise ValueError(
            f"Unsupported connector type '{connector_type}'. Supported: {sorted(_CONNECTOR_TYPES)}"
        )
    return cls(config)


SUPPORTED_CONNECTOR_TYPES = sorted(_CONNECTOR_TYPES)
