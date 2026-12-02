# Smart-Civic-Complaint-Understanding-Routing-System

## Run locally

The application has a Vite/React frontend and a FastAPI backend. Use Python 3.11 for the
backend (the API uses Python 3.10+ syntax and the pinned NumPy release requires Python 3.10+).

### 1. Prepare PostgreSQL

Create a PostgreSQL database, then load the schema and seed data from `sccu.sql`. For example:

```sh
psql -h localhost -U YOUR_POSTGRES_USER -d civic_complaint_understanding -f sccu.sql
```

Set `DATABASE_URL` in `backend/.env` to the SQLAlchemy PostgreSQL URL for that database:

```text
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/civic_complaint_understanding
```

Qwen through Groq is optional. The backend uses Groq's `qwen/qwen3.8-27b` model. To enable
it, add a newly generated `GROQ_API_KEY` to `backend/.env`. Do not put API keys in the frontend
or commit them. If a key has been shared publicly or in chat, revoke it and generate a
replacement. Restart the backend after changing its code or `.env`; for local development, run
Uvicorn with `--reload` so code changes are picked up automatically.

### 2. Install and start the backend

From the project root:

```sh
cd backend
python3.11 -m venv .venv311
source .venv311/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

The backend listens at `http://localhost:8000`. Keep it running on the host computer; the
frontend's `/api` proxy forwards requests to it. The first real model run may download model
weights from Hugging Face and can take several minutes. The active classifiers are the
fine-tuned mDeBERTa, LoRA mDeBERTa, and Qwen via Groq. Without `GROQ_API_KEY`, the local
classifiers still run; the Qwen card reports that it is unavailable.

### Admin access

There is no public admin registration. With the backend virtual environment active and
`backend/.env` configured, create an account from the `backend` directory:

```sh
python admin_auth.py create-admin
```

The first account is created as `super_admin`. Later accounts can be assigned a staff role;
department admins and officers need a valid department ID. Passwords are prompted without
echoing and stored as salted scrypt hashes. Open **Admin Portal** in the frontend and sign in
with that account. After signing in, a super admin can use **Register admin** in the dashboard
to create accounts for trusted staff. There is intentionally no public signup: account creation
requires an existing super-admin session.

Admins who can modify complaints can permanently delete them from the dashboard after confirmation.
Department admins and officers are restricted to complaints in their department; super admins can
delete complaints across departments. Deletions are recorded in the audit log and remove
complaint-linked records configured to cascade with the complaint.

The admin session is held in an HttpOnly, SameSite=Strict cookie and expires after eight hours.
For deployments, set `ADMIN_COOKIE_SECURE=true` and set `ADMIN_ALLOWED_ORIGINS` to a
comma-separated list of exact frontend origins (for example `https://civic.example.org`).
The local Vite origins are allowed by default for development. To use the admin portal from
another computer on your LAN, also add the host computer's exact frontend origin, such as
`http://192.168.1.25:5173`, to `ADMIN_ALLOWED_ORIGINS` in `backend/.env`. Include any local
origins you still use; when this variable is set, it replaces the development defaults. Restart
the backend after changing it.

### 3. Start the frontend

In another terminal, from the project root:

```sh
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` on the host computer. To let another computer use the app:

1. Connect both computers to the same trusted Wi-Fi/LAN.
2. Find the host computer's LAN IPv4 address (on macOS, try `ipconfig getifaddr en0`; on
   Windows, run `ipconfig` and use the IPv4 address for the connected adapter).
3. On the other computer, open `http://<host-LAN-IP>:5173` (for example,
   `http://192.168.1.25:5173`). Do not give them a `localhost` URL: that points to their own
   computer.
4. If the host firewall asks, allow incoming connections to port `5173` on the private network.
   The Vite proxy forwards `/api` requests to the backend on the host computer.
5. To use admin features from that computer, add its exact URL origin to
   `ADMIN_ALLOWED_ORIGINS` in `backend/.env` as described above, then restart the backend.

This setup is for a trusted local network, not public internet hosting. Do not expose the
development server or admin portal directly to the internet.

The Model Lab's **Live compare** and **Batch evaluation** call backend classifiers. Complaint
submission also uses the backend and requires PostgreSQL to save the resulting complaint.
Voice capture currently records audio but does not transcribe it; the displayed ASR examples
are sample text, not model output.
