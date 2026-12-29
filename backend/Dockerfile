FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt backend/requirements-tested.txt ./
RUN pip install --no-cache-dir -c requirements-tested.txt -r requirements.txt && pip check && \
    python -c "import typst, cv2, imagesize, importlib.util; assert importlib.util.find_spec('PIL') is None" && \
    useradd --create-home --uid 10001 phoneproof
COPY backend/ ./
COPY contracts/ /srv/contracts/
RUN mkdir -p /srv/backend/runtime && chown -R phoneproof:phoneproof /srv
USER phoneproof
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=${TRUSTED_PROXY_IPS:-127.0.0.1}"]
