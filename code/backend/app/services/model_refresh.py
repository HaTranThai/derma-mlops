import asyncio
import json
import logging

from app.core.config import settings
from app.services import model_store
from app.services.gradcam_service import GradCAM
from app.services.model_service import ModelService

logger = logging.getLogger("model_refresh")


def production_revision():
    if not model_store.exists(model_store.PROD_META):
        return None
    metadata = json.loads(model_store.get_bytes(model_store.PROD_META).decode())
    return f"{metadata.get('version')}:{metadata.get('tag')}"


def reload_if_changed(app):
    revision = production_revision()
    if revision is None or revision == getattr(app.state, "production_revision", None):
        return False
    model_service = ModelService()
    app.state.model_service = model_service
    app.state.gradcam = GradCAM(model_service.model, model_service.target_layer)
    app.state.production_revision = revision
    logger.warning("Da auto-reload Production model: %s (%s)", model_service.model_version, revision)
    return True


async def loop(app):
    while True:
        try:
            await asyncio.to_thread(reload_if_changed, app)
        except Exception as err:
            logger.warning("Kiem tra model Production moi that bai: %s", err)
        await asyncio.sleep(max(5, settings.MODEL_REFRESH_SECONDS))
