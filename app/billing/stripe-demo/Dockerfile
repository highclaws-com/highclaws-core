FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_APP=server.py

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
ARG STRIPE_PUBLISHABLE_KEY
RUN python -c "from pathlib import Path; p = Path('public/checkout.js'); p.write_text(p.read_text().replace('__STRIPE_PUBLISHABLE_KEY__', '${STRIPE_PUBLISHABLE_KEY}'))"

EXPOSE 4242

CMD ["python", "-m", "flask", "run", "--host=0.0.0.0", "--port=4242"]
