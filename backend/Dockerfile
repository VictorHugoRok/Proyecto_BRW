FROM python:3.14.10-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
WORKDIR /app
ENV PATH="/opt/brw-venv/bin:$PATH"
COPY requirements.txt constraints.txt ./
RUN --mount=type=cache,target=/root/.cache/pip python -m venv /opt/brw-venv && pip install -r requirements.txt -c constraints.txt && pip check
COPY brw brw
RUN groupadd --gid 10001 brw && useradd --uid 10001 --gid 10001 brw && mkdir /data && chown brw:brw /data
USER brw
EXPOSE 8000
CMD ["uvicorn", "brw.main:app", "--host", "0.0.0.0", "--port", "8000"]
