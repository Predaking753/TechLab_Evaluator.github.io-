# TechLab Performance Evaluator & Attendance System

## Setup
```bash
cd techlab_system
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # edit if using PostgreSQL
python3 app.py
```
Visit http://localhost:5000

## Notes
- Defaults to a local SQLite file (`techlab.db`) with zero config.
- For PostgreSQL, set `DATABASE_URL` in `.env` (see `.env.example`); connection
  pooling in `config.py` activates automatically.
- `db.create_all()` runs on startup for demo convenience — swap in
  Alembic migrations for real production deployments.
- The frontend auto-seeds 3 demo students on first load if the roster is empty.

## API quick reference
| Method | Route                     | Purpose                                   |
|--------|---------------------------|--------------------------------------------|
| GET/POST | /api/students            | List / create students                    |
| GET/POST | /api/attendance          | List / record attendance (upserts per day) |
| GET/POST | /api/evaluations         | List / submit 1-5 evaluations              |
| GET    | /api/dashboard-metrics    | Aggregated stats for Chart.js              |
| GET    | /api/export/excel         | Download styled .xlsx report               |
