FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY agent ./agent
COPY backend ./backend
COPY frontend/dist ./frontend/dist
COPY .agent ./.agent
COPY skills ./skills
RUN pip install --no-cache-dir .
EXPOSE 8000
CMD ["uvicorn", "backend.server:app", "--host", "0.0.0.0", "--port", "8000"]
