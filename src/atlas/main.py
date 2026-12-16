from fastapi import FastAPI

app = FastAPI(
    title="Atlas API",
    description="Agentic Knowledge Compiler",
    version="0.1.0",
)


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "atlas-api",
        "version": "0.1.0",
    }
