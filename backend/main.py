# -*- coding: utf-8 -*-

from typing import Callable, TypeVar

from fastapi import FastAPI, HTTPException
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import genai
import paper_recommendation

T = TypeVar("T")
MAX_RETRIES = 2

middleware = [
    Middleware(
        CORSMiddleware,
        allow_origins=['*'],
        allow_credentials=True,
        allow_methods=['*'],
        allow_headers=['*']
    )
]
app = FastAPI(middleware=middleware)

@app.get("/")
async def default():
    return {"result": "server_running"}

class ConvertRequest(BaseModel):
    base64: str


class PaperRequest(BaseModel):
    strings: list[str]
    top_clusters: int = Field(default=8, ge=2, le=10)


class ActionableGuidanceRequest(BaseModel):
    image: str  # Base64 encoded image
    overall_design_goal: str
    design_implications: list[str]  # Additional text input

class ModifyRequest(BaseModel):
    user_request: str
    original_html: str


def run_with_retries(operation: Callable[[], T], attempts: int = MAX_RETRIES) -> T:
    last_error: Exception | None = None

    for _ in range(attempts):
        try:
            return operation()
        except Exception as error:  # noqa: BLE001
            last_error = error

    raise HTTPException(status_code=500, detail=str(last_error))


@app.post("/analyze_screen")
async def analyze_screen(data: ConvertRequest):
    return {
        "result": run_with_retries(lambda: genai.elicit_design_info(data.base64))
    }

@app.post("/convert_html")
async def convert_html(data: ConvertRequest):
    return {
        "result": run_with_retries(lambda: genai.elicit_html(data.base64))
    }

@app.post("/recommend_papers")
async def recommend_papers(data: PaperRequest):
    return {
        "result": run_with_retries(
            lambda: paper_recommendation.implication_recommendation(
                data.strings,
                top_clusters=data.top_clusters,
            )
        )
    }

@app.post("/generate_actionable_guidances")
async def generate_actionable_guidances(data: ActionableGuidanceRequest):
    return {
        "result": run_with_retries(
            lambda: genai.generate_actionable_guidances(
                data.image,
                data.overall_design_goal,
                data.design_implications,
            )
        )
    }


@app.post("/modify_design")
async def modify_design(data: ModifyRequest):
    return {
        "result": run_with_retries(
            lambda: genai.modify_design(data.user_request, data.original_html)
        )
    }
