from fastapi import FastAPI

app = FastAPI(
    title = "ProjectHub API" ,
    description="collaborative project management platform",
    version="0.1.0",

)



@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": "ProjectHub",

    }

