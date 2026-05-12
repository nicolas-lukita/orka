import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.llm.client import ollama_client
from app.api.router import api_router
from app.rag.retriever import retriever
from app.tools.rag import set_retriever

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing database...")
    await init_db()

    set_retriever(retriever)
    logger.info("RAG retriever initialized")

    healthy = await ollama_client.health_check()
    if healthy:
        logger.info("Ollama connection OK")
    else:
        logger.warning("Ollama is not reachable -- agents will fail until it's available")

    yield

    await ollama_client.close()
    logger.info("Shutdown complete")


app = FastAPI(
    title="Orka",
    description="Multi-Agent AI Orchestration Platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
async def health():
    ollama_ok = await ollama_client.health_check()
    return {"status": "ok", "ollama": ollama_ok}
