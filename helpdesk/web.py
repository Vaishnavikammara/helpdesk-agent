"""Web app: a chat page, a text endpoint and a voice endpoint."""

import asyncio
import base64
import logging
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import voice
from .agent import AgentError, Helpdesk, open_helpdesk

log = logging.getLogger("uvicorn.error")
MAX_AUDIO_BYTES = 10 * 1024 * 1024
ThreadId = Annotated[str, Field(pattern=r"^[0-9a-f-]{36}$")]


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with open_helpdesk() as helpdesk:
        app.state.helpdesk = helpdesk
        yield


app = FastAPI(title="HR/IT helpdesk agent", lifespan=lifespan)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    thread_id: ThreadId


async def answer(request: Request, question: str, thread_id: str) -> dict:
    helpdesk: Helpdesk = request.app.state.helpdesk
    try:
        return asdict(await helpdesk.ask(question, thread_id))
    except AgentError as exc:
        log.error("Question failed: %s", exc)
        raise HTTPException(502, "The assistant couldn't answer just now. Check the server log, then try again.")


@app.get("/")
async def page() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/api/chat")
async def chat(request: Request, body: ChatRequest) -> dict:
    return await answer(request, body.question, body.thread_id)


@app.post("/api/voice")
async def voice_chat(request: Request, audio: Annotated[UploadFile, File()], thread_id: Annotated[ThreadId, Form()]) -> dict:
    data = await audio.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "That recording is too long.")
    try:
        question = await asyncio.to_thread(voice.transcribe, data)
    except Exception:
        log.exception("Transcription failed")
        raise HTTPException(400, "I couldn't read that recording.")
    if not question:
        raise HTTPException(422, "I didn't hear a question. Please try again.")
    reply = await answer(request, question, thread_id)
    speech = await asyncio.to_thread(voice.synthesise, reply["answer"])
    return {**reply, "audio": base64.b64encode(speech).decode()}
