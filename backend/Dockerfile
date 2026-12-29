FROM python:3.12 AS imaging
WORKDIR /build
COPY backend/build_imagingmath.py .
RUN pip install --no-cache-dir wheel==0.48.0 packaging==26.3 && \
    pip download --only-binary=:all: --no-deps pillow==13.0.0 && \
    wheel unpack -d unpacked pillow-*.whl && python build_imagingmath.py && \
    mkdir /patched && wheel pack -d /patched unpacked/pillow-13.0.0

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt backend/requirements-tested.txt ./
COPY --from=imaging /patched/ /patched/
RUN pip install --no-cache-dir /patched/*.whl && \
    pip install --no-cache-dir -c requirements-tested.txt -r requirements.txt && pip check && \
    python -c "from PIL import ImageMath, Image; assert ImageMath.lambda_eval(lambda x: x['a'] / 2, a=Image.new('I', (1,1), 6)).getpixel((0,0)) == 3" && \
    useradd --create-home --uid 10001 phoneproof
COPY backend/ ./
COPY contracts/ /srv/contracts/
RUN mkdir -p /srv/backend/runtime && chown -R phoneproof:phoneproof /srv
USER phoneproof
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=${TRUSTED_PROXY_IPS:-127.0.0.1}"]
