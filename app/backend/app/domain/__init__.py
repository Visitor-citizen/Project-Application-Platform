from fastapi import APIRouter
from . import admin, catalog, communication, governance, workflows
from .seed import seed

router = APIRouter()
for module in (catalog, workflows, communication, admin, governance):
    router.include_router(module.router)
