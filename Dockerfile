FROM python:3.12-slim

RUN apt-get update && apt-get install -y telnet && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
COPY port_checker.py .
COPY switch_client/ ./switch_client/
COPY database/ ./database/

RUN pip install --no-cache-dir -r requirements.txt

CMD ["python", "port_checker.py"]
