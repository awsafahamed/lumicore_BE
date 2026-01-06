# LumiCore Data Normalization Backend

Django REST API that fetches, normalizes, validates, and submits document data for the LumiCore technical challenge.

## Features
- Exponential backoff when communicating with the unreliable upstream API
- Normalizes inconsistent field names, date formats, and amount values
- Removes duplicates and reports validation issues for each record
- Exposes REST endpoints consumed by the Next.js frontend
- Provides validation and submission helpers for inline-edited data

## Getting Started

Prereq: Python 3.8+

### 1. Create and activate a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\activate
```

### 2. Install dependencies
```powershell
pip install -r requirements.txt
```

### 3. Configure environment variables
Create a `.env` file in the project root:
```
DJANGO_SECRET_KEY=your-secret-key
DJANGO_DEBUG=true
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
CORS_ALLOWED_ORIGINS=http://localhost:3000
CANDIDATE_ID=2803693
```

### 4. Run migrations and start the server
```powershell
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

### 5. Helpful commands
- `python manage.py test` – run the unit test suite

## API Endpoints

| Method | Path           | Description |
|--------|----------------|-------------|
| GET    | `/api/health/` | Health check |
| GET    | `/api/data/`   | Fetch raw data from upstream API, normalize it, and return both raw and cleaned data |
| POST   | `/api/validate/` | Validate client-edited items before submission |
| POST   | `/api/submit/` | Submit the cleaned dataset to the LumiCore scoring API |

## Deployment Notes
- Set `DJANGO_DEBUG=false` and provide a strong `DJANGO_SECRET_KEY`
- Configure `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` for your deployed domains
- Railway/Render/Heroku compatible via `gunicorn` (add to Procfile)
