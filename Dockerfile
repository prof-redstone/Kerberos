FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

COPY . .

# No external dependencies yet: the demo uses only the Python standard library.
CMD ["python", "-m", "client.main"]
