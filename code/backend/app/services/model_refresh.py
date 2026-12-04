import asyncio
import logging
from threading import Lock

from app.core.config import settings
from app.services import model_store
from app.services.gradcam_service import GradCAM
from app.services.model_service import ModelService

logger = logging.getLogger("model_refresh")
_reload_lock = Lock()


def _revision(metadata):
    if not metadata:
        return None
    version = f"{metadata.get('version')}:{metadata.get('tag')}"
    if metadata.get("sha256"):
        return f"{version}:{metadata['sha256']}"
    return version


def production_revision():
    return _revision(model_store.production_metadata())


def reload_if_changed(app, force=False):
    with _reload_lock:
        metadata = model_store.production_metadata()
        revision = _revision(metadata)
        if not force and (revision is None or revision == getattr(app.state, "production_revision", None)):
            return False
        model_service = ModelService(production_metadata=metadata)
        gradcam = GradCAM(model_service.model, model_service.target_layer)
        app.state.inference = (model_service, gradcam)
        app.state.model_service = model_service
        app.state.gradcam = gradcam
        app.state.production_revision = revision
        logger.info("Đã nạp Production model %s (%s)", model_service.model_version, revision)
        return True


async def loop(app):
    while True:
        try:
            await asyncio.to_thread(reload_if_changed, app)
        except Exception as err:
            logger.warning("Kiểm tra model Production thất bại: %s", err)
        await asyncio.sleep(max(5, settings.MODEL_REFRESH_SECONDS))
