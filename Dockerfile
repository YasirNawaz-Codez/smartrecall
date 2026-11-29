FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY . .

# Render (and most hosts) provide $PORT; default to 8000 for local Docker runs.
ENV PORT=8000
EXPOSE 8000

# create_app() is an application factory, so gunicorn needs the factory syntax.
CMD gunicorn "backend.app:create_app()" --bind 0.0.0.0:${PORT} --workers 1 --timeout 120
