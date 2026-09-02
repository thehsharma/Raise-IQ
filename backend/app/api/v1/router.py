"""Version 1 API router.

Every endpoint module is mounted here, and this router is mounted once in
``main.py``. Versioning the prefix (``/api/v1``) means a future breaking change
can ship as ``/api/v2`` without breaking existing clients.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    analytics,
    auth,
    costing,
    customers,
    engineering,
    health,
    inventory,
    knowledge,
    orders,
    quotations,
    rfqs,
    users,
    whatsapp,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(engineering.router)
api_router.include_router(customers.router)
api_router.include_router(rfqs.router)
api_router.include_router(inventory.router)
api_router.include_router(costing.router)
api_router.include_router(quotations.router)
api_router.include_router(orders.router)
api_router.include_router(knowledge.router)
api_router.include_router(analytics.router)
api_router.include_router(whatsapp.router)
