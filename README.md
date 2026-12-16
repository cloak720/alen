# SkillSwap — Student Skill Exchange Platform

SkillSwap is a peer-to-peer learning platform where students trade skills instead of money.
A student who knows Python but wants to learn design gets matched with a student who knows
design and wants to learn Python. They send a request, chat once it is accepted, schedule
sessions, and review each other afterwards.

Built with **Python (Flask)**, **MySQL**, and plain **HTML, CSS and JavaScript** (no CSS or JS frameworks).

---

## Features

| Module | What it does |
| --- | --- |
| **Student profiles** | Registration, login, logout, profile photo upload, bio, college, department, password change |
| **Skills** | Skills you can *teach* and want to *learn*, each with a level (Beginner → Expert) |
| **Skill matching** | Ranks every student by teach/learn compatibility, shows a match %, highlights mutual swaps |
| **Explore** | Search by name, college or skill; filter by skill, department and minimum level; sort |
| **Requests** | Send a learning request with a message and an optional proposed time; accept, decline or cancel |
| **Chat** | Private messages between the two students of an accepted request, with timestamps, unread counts and live updates |
| **Sessions** | Schedule sessions, see upcoming / awaiting completion / history / cancelled, mark as completed |
| **Reviews** | 1–5 star rating and written feedback after a completed session, average rating on profiles |
| **Dashboard** | Live stats, top matches, upcoming sessions, incoming requests, recent messages, profile checklist |

### Rules the app enforces

These are checked in the Flask routes **and** inside MySQL (constraints and triggers), so they hold
even if someone inserts rows directly from MySQL Workbench:

- A student cannot send a request to themselves.
- A request must be for a skill the receiver actually teaches.
- Only one *active* (pending or accepted) request per sender, receiver and skill.
- Request status changes: `PENDING → ACCEPTED / REJECTED` (receiver only), `PENDING → CANCELLED` (sender only).
- Chat is only open for accepted requests, and only to its two participants.
- Sessions can only be scheduled for accepted requests, in the future, without overlapping.
- A session can be marked completed only after its start time, by a participant.
- Reviews only for completed sessions, only by the two participants, once per person per session, rating 1–5.

### How the match % is calculated

For every other student:

```
50 points  if they teach at least one skill you want to learn   (+10 × share of your learning list they cover)
25 points  if they want to learn at least one skill you teach      (+5 × share of their learning list you cover)
10 points  × their average teaching level for those skills         (Beginner = 0.25 … Expert = 1)
```

A match is **mutual** when both of the first two conditions are true. Mutual matches are listed first.

---

## Tech stack

- Python 3.10+ and Flask 3 (blueprints, sessions, Jinja templates)
- MySQL 8.0 with `mysql-connector-python` (connection pool, parameterized queries only)
- Werkzeug password hashing
- Vanilla CSS (custom design system) and vanilla JavaScript

## Project structure

```
alen/
├── app.py               # Flask app factory, error handlers, before_request hooks
├── config.py            # Settings loaded from .env
├── database.py          # MySQL connection pool and query helpers
├── init_db.py           # Creates the database, tables, triggers and sample data
├── utils.py             # Login guard, CSRF tokens, validation, template filters
├── schema.sql           # Tables, keys, indexes, constraints and triggers
├── sample_data.sql      # 12 demo students with requests, chats, sessions and reviews
├── requirements.txt
├── .env.example
├── models/              # All SQL lives here, one file per table/area
│   ├── users.py
│   ├── skills.py        # includes the matching algorithm
│   ├── requests.py
│   ├── chat.py
│   ├── sessions.py
│   └── reviews.py
├── routes/              # Flask blueprints (HTTP + validation only)
│   ├── auth.py
│   ├── dashboard.py
│   ├── skills.py        # explore, matches, profile, edit profile
│   ├── requests.py
│   ├── chat.py
│   ├── sessions.py
│   └── reviews.py
├── templates/
│   ├── base.html, _app.html, _public.html, _macros.html, _icons.html, error.html
│   ├── index.html       # landing page
│   ├── auth/            # login, register
│   ├── dashboard/       # dashboard
│   ├── students/        # explore, matches, profile, edit profile
│   ├── requests/        # incoming and outgoing requests
│   ├── chat/            # private chat
│   └── sessions/        # sessions, reviews, review form
└── static/
    ├── css/app.css
    ├── js/app.js
    ├── images/
    └── uploads/         # profile pictures (not committed)
```

## Database

Six tables: `users`, `skills`, `requests`, `sessions`, `reviews`, `messages`.

```
users ─┬─< skills
       ├─< requests (sender_id, receiver_id) >── skills (skill_id)
       │       ├─< messages
       │       └─< sessions ─< reviews (reviewer_id, reviewed_user_id → users)
```

See [`schema.sql`](schema.sql) for every column, key, index, check constraint and trigger.

---

## Setup on Windows with VS Code

### 1. Install the tools

1. **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). On the first installer screen tick **"Add python.exe to PATH"**.
2. **MySQL 8.0** using the [MySQL Installer for Windows](https://dev.mysql.com/downloads/installer/). Choose *Server only* or *Developer default*, and remember the **root password** you set.
3. **VS Code** from [code.visualstudio.com](https://code.visualstudio.com/), plus the **Python** extension (by Microsoft).

Check they work in a new PowerShell window:

```powershell
python --version
```

```powershell
mysql --version
```

> If `mysql` is not recognised, MySQL is usually at `C:\Program Files\MySQL\MySQL Server 8.0\bin`. You can still use MySQL Workbench for step 5.

### 2. Get the code

```powershell
git clone https://github.com/cloak720/alen.git
```

```powershell
cd alen
```

```powershell
code .
```

### 3. Create a virtual environment and install packages

In VS Code open the terminal with **Ctrl + `** (it opens in PowerShell) and run:

```powershell
python -m venv venv
```

```powershell
.\venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt
```

> If PowerShell says running scripts is disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again.
> In VS Code press **Ctrl + Shift + P → "Python: Select Interpreter"** and choose the one inside `venv`.

### 4. Configure the environment

```powershell
copy .env.example .env
```

Open `.env` and set your MySQL password (and any other value that differs on your machine):

```
SECRET_KEY=any-long-random-text
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_root_password
DB_NAME=skill_exchange
```

### 5. Create the MySQL database

**Option A — one command (recommended):**

```powershell
python init_db.py
```

This creates the `skill_exchange` database, all tables and triggers, and loads the sample data.
Use `python init_db.py --no-sample` for an empty database. Running it again resets everything.

**Option B — MySQL Workbench:** open `schema.sql`, run it with the ⚡ button, then open and run `sample_data.sql`.

**Option C — MySQL command line:**

```powershell
mysql -u root -p -e "source schema.sql; source sample_data.sql;"
```

### 6. Run the application

```powershell
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

To run with auto-reload while developing, set `FLASK_DEBUG=1` in `.env`.

---

## Demo accounts

Every sample account uses the password **`Demo@123`**.

| Student | Email | Good for showing |
| --- | --- | --- |
| Aarav Menon (MCA) | `aarav@skillswap.demo` | Main demo: mutual match, pending requests, unread chat, session to complete, reviews to write |
| Diya Sharma (Design) | `diya@skillswap.demo` | The other side of Aarav's exchange, incoming Figma request |
| Arjun Reddy (Data Science) | `arjun@skillswap.demo` | Teacher with several sessions and reviews |
| Kabir Singh (Visual Comm.) | `kabir@skillswap.demo` | Pending and rejected requests |

Other accounts: `rohan`, `ananya`, `meera`, `sneha`, `vikram`, `nisha`, `farhan`, `isha` — all `@skillswap.demo`.

### Suggested demo flow

1. Open the landing page, then log in as **Aarav**.
2. Dashboard: point out the stats, top matches and the "session needs completion" notice.
3. **Matches** → open **Diya** (mutual, 91%) to explain the match score.
4. **Requests** → accept Ananya's request (it books her proposed time automatically) and decline Farhan's.
5. **Messages** → chat with Ananya. Log in as Ananya in a private window to see messages arrive live.
6. **Sessions** → mark the past ML session as completed, then leave a review.
7. **Edit profile** → add a skill and upload a photo; watch the matches update.

---

## Security notes

- Passwords hashed with Werkzeug (`generate_password_hash` / `check_password_hash`).
- Every SQL statement uses parameters (`%s`), never string formatting of user input.
- CSRF token on every form and on chat requests.
- Session cookie is HTTP-only with `SameSite=Lax`; logout is a POST.
- All app pages require login; users can only see or change their own requests, chats, sessions and reviews.
- Uploaded images are limited to PNG/JPG/WEBP, 2 MB, and stored under random file names.
- Database credentials come from `.env`, which is not committed.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `Access denied for user 'root'` | Wrong `DB_PASSWORD` in `.env` |
| `Can't connect to MySQL server` | Start the **MySQL80** service (Win + R → `services.msc`) or check `DB_PORT` |
| `Unknown database 'skill_exchange'` | Run `python init_db.py` |
| `ModuleNotFoundError: flask` | Activate the virtual environment first: `.\venv\Scripts\Activate.ps1` |
| Port 5000 already in use | `flask --app app run --port 5050` |
