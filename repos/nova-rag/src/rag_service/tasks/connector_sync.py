"""
Celery tasks for connector synchronisation.

``sync_connector_task``  — pull records from one connector and push them into the
normal document pipeline (create/update ``rag_files``, then queue processing).
``scan_connectors_task`` — periodic scheduler: dispatches every enabled connector
whose interval has elapsed. Registered on Celery Beat.
"""

import asyncio
import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from sqlalchemy import select

from .celery_app import celery_app
from ..config import get_settings
from ..database import get_db_session, reset_db_state
from ..logging_config import get_logger
from ..models import Connector, ConnectorSyncRun, File as FileModel
from ..models import FileDocument
from ..services.connectors import get_connector

logger = get_logger(__name__)
settings = get_settings()


def _content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


async def _sync_connector_async(connector_id: UUID) -> Dict[str, Any]:
    """Pull from one connector and enqueue changed documents for processing."""
    from .document_processing import process_file_task  # local import avoids cycles

    async with get_db_session() as db:
        result = await db.execute(select(Connector).where(Connector.id == connector_id))
        connector = result.scalar_one_or_none()
        if connector is None:
            return {"status": "failed", "error": "connector not found"}

        run = ConnectorSyncRun(
            connector_id=connector.id,
            project_id=connector.project_id,
            status="running",
            mode=connector.sync_mode,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)

        config = dict(connector.config or {})
        watermark = connector.watermark if connector.sync_mode == "incremental" else None
        collection_id = connector.collection_id
        project_id = connector.project_id
        connector_acl = connector.acl
        connector_name = connector.name
        connector_type = connector.connector_type
        owner = (connector.config or {}).get("owner")
        cadence_days = (connector.config or {}).get("update_cadence_days")

    synced = 0
    failed = 0
    errors: List[str] = []
    new_watermark = watermark

    try:
        impl = get_connector(connector_type, config)
        if collection_id is None:
            raise ValueError("connector has no collection_id; documents cannot be indexed")
        # Blocking IO: run in a thread so the worker loop is not blocked
        records = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: impl.fetch(watermark=watermark, limit=settings.connector_batch_limit),
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(f"Connector {connector_id} fetch failed: {exc}")
        async with get_db_session() as db:
            result = await db.execute(select(Connector).where(Connector.id == connector_id))
            connector = result.scalar_one_or_none()
            if connector:
                connector.last_status = "failed"
                connector.last_error = str(exc)[:1000]
            run_result = await db.execute(select(ConnectorSyncRun).where(ConnectorSyncRun.id == run.id))
            run_row = run_result.scalar_one_or_none()
            if run_row:
                run_row.status = "failed"
                run_row.error = str(exc)[:1000]
                run_row.finished_at = datetime.now(timezone.utc)
            await db.commit()
        return {"status": "failed", "error": str(exc)}

    for record in records:
        try:
            digest = _content_hash(record.content or (record.source_file_path or ""))
            source_ref = f"connector:{connector_id}:{record.external_id}"
            # Source-system ACL wins; connector-level ACL is the default
            effective_acl = record.acl or connector_acl

            async with get_db_session() as db:
                existing_result = await db.execute(
                    select(FileModel).where(
                        FileModel.project_id == project_id,
                        FileModel.source_ref == source_ref,
                        FileModel.deleted_at.is_(None),
                    )
                )
                existing = existing_result.scalar_one_or_none()

                if existing and existing.content_hash == digest:
                    # Unchanged -> skip (this is what makes incremental sync cheap)
                    continue

                file_id = existing.id if existing else uuid4()
                ext = ""
                if record.source_file_path:
                    ext = os.path.splitext(record.source_file_path)[1]
                else:
                    ext = os.path.splitext(record.title)[1] or ".txt"
                filename = record.title if record.title.endswith(ext) else f"{record.title}{ext}"
                storage_path = os.path.join(settings.upload_dir, f"{file_id}{ext}")
                os.makedirs(os.path.dirname(storage_path) or ".", exist_ok=True)

                if record.source_file_path and os.path.exists(record.source_file_path):
                    # Preserve native format so PDF/Word/Excel parsers can be used
                    import shutil

                    shutil.copyfile(record.source_file_path, storage_path)
                    file_size = os.path.getsize(storage_path)
                    mime = record.content_type or "application/octet-stream"
                else:
                    with open(storage_path, "w", encoding="utf-8") as fh:
                        fh.write(record.content or "")
                    file_size = os.path.getsize(storage_path)
                    mime = record.content_type or "text/plain"

                lineage_extra = {
                    "connector_id": str(connector_id),
                    "connector_name": connector_name,
                    "sync_run_id": str(run.id),
                    "external_id": record.external_id,
                    "synced_at": datetime.now(timezone.utc).isoformat(),
                    "owner": owner,
                    "update_cadence_days": cadence_days,
                }

                if existing:
                    # Replace old chunks; the pipeline will re-create them
                    from sqlalchemy import delete

                    await db.execute(delete(FileDocument).where(FileDocument.file_id == existing.id))
                    previous_version = existing.version or 1
                    existing.storage_path = storage_path
                    existing.file_size = file_size
                    existing.content_type = mime
                    existing.content_hash = digest
                    existing.version = previous_version + 1
                    existing.status = "pending"
                    existing.original_filename = filename
                    existing.lineage = {**lineage_extra, "previous_version": previous_version}
                    if effective_acl is not None:
                        existing.acl = effective_acl
                else:
                    db.add(
                        FileModel(
                            id=file_id,
                            project_id=project_id,
                            collection_id=collection_id,
                            original_filename=filename,
                            file_size=file_size,
                            content_type=mime,
                            storage_provider="local",
                            storage_path=storage_path,
                            storage_metadata={"connector_id": str(connector_id)},
                            status="pending",
                            source_type="connector",
                            source_ref=source_ref,
                            content_hash=digest,
                            version=1,
                            acl=effective_acl,
                            lineage={**lineage_extra, "previous_version": None},
                        )
                    )
                await db.commit()

            process_file_task.delay(str(file_id), str(collection_id), False)
            synced += 1

            if record.updated_at and (new_watermark is None or record.updated_at > new_watermark):
                new_watermark = record.updated_at

        except Exception as exc:  # noqa: BLE001 - one bad record must not stop the run
            failed += 1
            errors.append(f"{record.external_id}: {exc}")
            logger.warning(f"Failed to sync record {record.external_id}: {exc}")

    async with get_db_session() as db:
        result = await db.execute(select(Connector).where(Connector.id == connector_id))
        connector = result.scalar_one_or_none()
        if connector:
            connector.last_synced_at = datetime.now(timezone.utc)
            connector.last_status = "success" if failed == 0 else "partial"
            connector.last_error = "; ".join(errors)[:1000] if errors else None
            if connector.sync_mode == "incremental" and new_watermark:
                connector.watermark = new_watermark

        run_result = await db.execute(select(ConnectorSyncRun).where(ConnectorSyncRun.id == run.id))
        run_row = run_result.scalar_one_or_none()
        if run_row:
            run_row.status = "success" if failed == 0 else "partial"
            run_row.documents_synced = synced
            run_row.documents_failed = failed
            run_row.error = "; ".join(errors)[:1000] if errors else None
            run_row.finished_at = datetime.now(timezone.utc)
            run_row.details = {"records_fetched": len(records)}
        await db.commit()

    return {
        "status": "success" if failed == 0 else "partial",
        "connector_id": str(connector_id),
        "synced": synced,
        "failed": failed,
        "fetched": len(records),
    }


@celery_app.task(name="sync_connector_task")
def sync_connector_task(connector_id: str) -> Dict[str, Any]:
    """Celery entry point for a single connector sync."""
    try:
        reset_db_state()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(_sync_connector_async(UUID(connector_id)))
        finally:
            reset_db_state()
            loop.close()
    except Exception as exc:  # noqa: BLE001
        logger.error(f"sync_connector_task failed for {connector_id}: {exc}")
        return {"status": "failed", "connector_id": connector_id, "error": str(exc)}


async def _scan_connectors_async() -> Dict[str, Any]:
    """Dispatch every connector whose sync interval has elapsed."""
    now = datetime.now(timezone.utc)
    dispatched: List[str] = []

    async with get_db_session() as db:
        result = await db.execute(
            select(Connector).where(
                Connector.is_enabled.is_(True),
                Connector.deleted_at.is_(None),
                Connector.interval_seconds > 0,
            )
        )
        connectors = result.scalars().all()

        for connector in connectors:
            last = connector.last_synced_at
            if last is not None and last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            due = last is None or (now - last) >= timedelta(seconds=connector.interval_seconds)
            if due:
                dispatched.append(str(connector.id))

    for connector_id in dispatched:
        sync_connector_task.delay(connector_id)

    if dispatched:
        logger.info(f"Dispatched {len(dispatched)} connector syncs")
    return {"dispatched": dispatched, "checked_at": now.isoformat()}


@celery_app.task(name="scan_connectors_task")
def scan_connectors_task() -> Dict[str, Any]:
    """Periodic scheduler for connector syncs (registered on Celery Beat)."""
    try:
        reset_db_state()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(_scan_connectors_async())
        finally:
            reset_db_state()
            loop.close()
    except Exception as exc:  # noqa: BLE001
        logger.error(f"scan_connectors_task failed: {exc}")
        return {"dispatched": [], "error": str(exc)}
