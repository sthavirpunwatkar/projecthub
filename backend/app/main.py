from fastapi import FastAPI
from app.api.v1 import api_router


app = FastAPI(
    title = "ProjectHub API" ,
    description="collaborative project management platform",
    version="0.1.0",

)

app.include_router(api_router)

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": "ProjectHub",

    }
