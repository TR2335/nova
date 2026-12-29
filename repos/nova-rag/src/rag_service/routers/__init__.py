"""
FastAPI routers for the RAG service.
"""

from . import collections, files, health, monitoring, embedding_config, websites, qa
from . import governance, connectors, assets, model_gateway

__all__ = [
    "collections",
    "files",
    "health",
    "monitoring",
    "embedding_config",
    "websites",
    "qa",
    "governance",
    "connectors",
    "assets",
    "model_gateway",
]
