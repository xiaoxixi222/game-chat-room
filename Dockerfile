FROM python:3.14-slim
WORKDIR /app

# Copy project config and source
COPY pyproject.toml README.md ./
COPY src/ src/
COPY src/game_chat_room/ai_client/memories /app/memories

# Install runtime dependencies
RUN pip install --no-cache-dir -e .

# Copy pre-built Vue dashboard (run `cd dashboard && npm run build` first)
COPY src/game_chat_room/server/static/ src/game_chat_room/server/static/

# Create data directories
RUN mkdir -p records log

EXPOSE 9876

ENTRYPOINT ["python", "src/main.py"]
CMD ["server"]
