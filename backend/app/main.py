from fastapi import FastAPI
from app.api.routes import tasks

app = FastAPI(
    title = "ProjectHub API" ,
    description="collaborative project management platform",
    version="0.1.0",

)

app.include_router(tasks.router)

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": "ProjectHub",

    }
