FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home lens
RUN install -o lens -g lens -d /home/lens/backups
COPY lens lens
COPY static static
COPY examples examples
USER lens
ENV LENS_DB=/home/lens/lens.sqlite PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python","-m","uvicorn","lens.api:app","--host","0.0.0.0","--port","8000","--no-access-log"]
