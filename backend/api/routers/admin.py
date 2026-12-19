import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.api.dependencies import get_db, request_id
from backend.api.schemas import AdminVideoResponse, IngestVideoRequest, IngestVideoResponse, IngestedVideoResponse
from backend.business.ingestion import VideoAlreadyIngestedError, VideoNotIngestedError, ingest_video_url, update_video_url
from backend.data_access.repositories import videos as video_repo
from backend.integrations.transcription import get_audio_clipper, get_transcriber

router = APIRouter(tags=["admin"])
api_logger = logging.getLogger("backend.api.access")


@router.get("/admin/ingestion/videos", response_model=list[AdminVideoResponse])
def list_admin_ingested_videos(db: Session = Depends(get_db)) -> list[AdminVideoResponse]:
    videos = video_repo.list_newest_first(db)
    return [
        AdminVideoResponse(
            id=video.id,
            youtube_video_id=video.youtube_video_id,
            url=video.url,
            title=video.title,
            ingested_at=video.created_at,
        )
        for video in videos
    ]


@router.post("/admin/ingestion/videos", response_model=IngestVideoResponse)
async def admin_ingest_video_descriptions(
    payload: IngestVideoRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestVideoResponse:
    req_id = request_id(request)
    try:
        ingested = await ingest_video_url(db, payload.video_url, get_audio_clipper(), get_transcriber())
    except VideoAlreadyIngestedError as exc:
        api_logger.warning(
            "event=ingestion_rejected request_id=%s operation=ingest reason=already_ingested video_url=%r",
            req_id,
            payload.video_url,
        )
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        api_logger.exception(
            "event=ingestion_failed request_id=%s operation=ingest video_url=%r",
            req_id,
            payload.video_url,
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return IngestVideoResponse(
        video=IngestedVideoResponse(
            youtube_video_id=ingested.youtube_video_id,
            url=ingested.url,
            title=ingested.title,
            intervals_imported=ingested.intervals_imported,
            intervals_updated=ingested.intervals_updated,
            intervals_removed=ingested.intervals_removed,
            intervals_unchanged=ingested.intervals_unchanged,
        )
    )


@router.put("/admin/ingestion/videos", response_model=IngestVideoResponse)
async def admin_update_video_descriptions(
    payload: IngestVideoRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestVideoResponse:
    req_id = request_id(request)
    try:
        updated = await update_video_url(db, payload.video_url, get_audio_clipper(), get_transcriber())
    except VideoNotIngestedError as exc:
        api_logger.warning(
            "event=ingestion_rejected request_id=%s operation=update reason=not_ingested video_url=%r",
            req_id,
            payload.video_url,
        )
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        api_logger.exception(
            "event=ingestion_failed request_id=%s operation=update video_url=%r",
            req_id,
            payload.video_url,
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return IngestVideoResponse(
        video=IngestedVideoResponse(
            youtube_video_id=updated.youtube_video_id,
            url=updated.url,
            title=updated.title,
            intervals_imported=updated.intervals_imported,
            intervals_updated=updated.intervals_updated,
            intervals_removed=updated.intervals_removed,
            intervals_unchanged=updated.intervals_unchanged,
        )
    )
