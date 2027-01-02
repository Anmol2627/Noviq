"""Authorized uploads and read-only access to local dataset contents."""

from collections.abc import AsyncIterator
from threading import Lock
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from noviq.analytics.profiling import (
    MAX_PREVIEW_COLUMNS,
    MAX_PREVIEW_ROWS,
    DatasetPreview,
    preview_dataset,
)
from noviq.analytics.tabular import MAX_FILE_BYTES, DatasetValidationError
from noviq.api.requests import APIError
from noviq.datasets import FORMATS, DatasetService
from noviq.storage import Dataset, WorkspaceFull
from noviq.workspace import authorized

MAX_BODY_BYTES = MAX_FILE_BYTES + 64 * 1024
_init_lock = Lock()
_bearer = HTTPBearer(auto_error=False, scheme_name="WorkspaceKey")
router = APIRouter(
    prefix="/datasets",
    tags=["Datasets"],
    responses={code: {"model": APIError} for code in (401, 404, 422)},
)


def require_workspace(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> DatasetService:
    state = request.app.state
    if not credentials or not authorized(state.workspace, credentials.credentials):
        raise HTTPException(401)
    with _init_lock:
        if not hasattr(state, "datasets"):
            state.datasets = DatasetService(state.workspace)
        return state.datasets


Workspace = Annotated[DatasetService, Depends(require_workspace)]


async def _limited_body(request: Request) -> AsyncIterator[bytes]:
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            raise HTTPException(413)
        yield chunk


class _UploadParser(MultiPartParser):
    # A truncated body may contain a complete first part but lack its final boundary.
    complete = False

    def on_end(self) -> None:
        self.complete = True


async def _upload(request: Request) -> tuple[str, bytes, str | None]:
    content_type = request.headers.get("content-type", "").partition(";")[0]
    if content_type.strip().lower() != "multipart/form-data":
        raise HTTPException(415)
    parser = _UploadParser(
        request.headers,
        _limited_body(request),
        max_files=1,
        max_fields=1,
        max_part_size=256,
    )
    try:
        form = await parser.parse()
    except MultiPartException:
        raise HTTPException(422) from None
    try:
        file = form.get("file")
        sheet = form.get("sheet")
        if (
            not parser.complete
            or len(form.multi_items()) != len(form)
            or set(form) - {"file", "sheet"}
            or not isinstance(file, UploadFile)
            or (sheet is not None and not isinstance(sheet, str))
        ):
            raise HTTPException(422)
        name = file.filename or ""
        if not name or len(name) > 255 or any(c in name for c in "/\\:\x00"):
            raise HTTPException(422)
        stem, _, suffix = name.rpartition(".")
        if not stem.strip() or suffix.lower() not in FORMATS:
            raise HTTPException(415)
        content = await file.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            raise HTTPException(413)
        return suffix.lower(), content, sheet or None
    finally:
        await form.close()


# Describe the form explicitly so FastAPI defers reading it until after authorization.
_form_schema = {
    "type": "object",
    "required": ["file"],
    "properties": {
        "file": {"type": "string", "format": "binary"},
        "sheet": {"type": "string", "maxLength": 31},
    },
}


@router.post(
    "",
    status_code=201,
    responses={code: {"model": APIError} for code in (409, 413, 415)},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"multipart/form-data": {"schema": _form_schema}},
        }
    },
)
async def upload_dataset(request: Request, service: Workspace) -> Dataset:
    """Upload one CSV, JSON or XLSX file up to 5 MiB. Specify a sheet for multiple worksheets."""
    format, content, sheet = await _upload(request)
    try:
        return await run_in_threadpool(service.create, format, content, sheet)
    except DatasetValidationError:
        raise HTTPException(422) from None
    except WorkspaceFull:
        raise HTTPException(409) from None


@router.get("")
def list_datasets(service: Workspace) -> list[Dataset]:
    return service.store.list_datasets()


@router.get("/{dataset_id}")
def get_dataset(dataset_id: UUID, service: Workspace) -> Dataset:
    dataset = service.store.get(dataset_id)
    if dataset is None:
        raise HTTPException(404)
    return dataset


@router.get("/{dataset_id}/preview")
def preview(
    dataset_id: UUID,
    service: Workspace,
    max_rows: Annotated[int, Query(ge=1, le=MAX_PREVIEW_ROWS)] = 5,
    max_columns: Annotated[int, Query(ge=1, le=MAX_PREVIEW_COLUMNS)] = 10,
) -> DatasetPreview:
    frame = service.load(dataset_id)
    if frame is None:
        raise HTTPException(404)
    return preview_dataset(frame, max_rows=max_rows, max_columns=max_columns)


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: UUID, service: Workspace) -> Response:
    """Remove the stored copy and its metadata from this workspace."""
    if not service.store.delete(dataset_id):
        raise HTTPException(404)
    return Response(status_code=204)
