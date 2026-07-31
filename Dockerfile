FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py index.html ./
EXPOSE 8092
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:8092", "--access-logfile", "-", "app:app"]
