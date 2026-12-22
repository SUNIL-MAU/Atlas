from fastapi import FastAPI

from atlas.api.routes.documents import router as documents_router

app = FastAPI(
    title="Atlas Knowledge Compiler",
    description="Agentic knowledge engineering platform",
    version="0.1.0",
)


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "atlas-api",
        "version": "0.1.0",
    }


app.include_router(
    documents_router,
    prefix="/api/v1",
)
