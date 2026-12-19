FROM python:3.13-slim

RUN useradd --create-home app
WORKDIR /app
RUN chown app /app
USER app
ENV PATH=/home/app/.local/bin:$PATH PYTHONUNBUFFERED=1 DATA_DIR=/app/data

COPY --chown=app requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

COPY --chown=app . .
# Put the embedding, Whisper and Piper models and the policy index in the image,
# so the first question is quick and nothing is downloaded at run time.
RUN python -m helpdesk.rag && python -m helpdesk.voice

EXPOSE 8000
CMD ["uvicorn", "helpdesk.web:app", "--host", "0.0.0.0", "--port", "8000"]
