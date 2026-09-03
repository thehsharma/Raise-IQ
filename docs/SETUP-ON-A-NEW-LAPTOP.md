# Running RaiseIQ on a new laptop

Written for someone who has never run this project before. Assumes nothing is
installed. Takes about 20 minutes, most of which is downloads.

Works on **Windows**, **Mac** and **Linux**. Where the commands differ, both are
shown.

---

## What you are installing

| | Why |
|---|---|
| **Python 3.11+** | Runs the backend (the part that does the calculations) |
| **Node.js 20+** | Runs the frontend (the part you click on) |
| **Git** | Downloads the code |

You do **not** need: a database server, Docker, an OpenAI or Anthropic API key,
a Meta/WhatsApp account, or an internet connection after the first setup.

---

## Step 1 — Install the three tools

### Windows

1. **Python** — [python.org/downloads](https://www.python.org/downloads/)
   ⚠️ On the first screen, tick **"Add python.exe to PATH"** before clicking
   Install. If you miss it, nothing else will work and you will have to
   reinstall.
2. **Node.js** — [nodejs.org](https://nodejs.org) → the **LTS** button.
3. **Git** — [git-scm.com/download/win](https://git-scm.com/download/win).
   Accept every default.

Then open **PowerShell** (press Start, type `powershell`).

### Mac

Open **Terminal** (press ⌘+Space, type `terminal`), then:

```bash
# Installs Homebrew, the Mac package manager, if it isn't there already
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

brew install python@3.11 node git
```

### Check it worked

```bash
python --version     # Mac/Linux: python3 --version
node --version
git --version
```

You need Python **3.11 or higher** and Node **20 or higher**. If a command says
"not found", the install did not finish — on Windows, that is usually the
"Add to PATH" tickbox.

---

## Step 2 — Download the code

```bash
git clone https://github.com/thehsharma/Raise-IQ.git
cd Raise-IQ
git checkout claude/raiseiq-audit-stabilize-f42xs8
```

> That last line matters. The code lives on that branch, not on `main`.

---

## Step 3 — Start the backend

```bash
cd backend
```

**Create a virtual environment.** This keeps RaiseIQ's Python packages separate
from everything else on the machine, so it cannot break other projects:

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# Mac / Linux
python3 -m venv .venv
source .venv/bin/activate
```

Your prompt now starts with `(.venv)`. If it does not, the activate command did
not work — try again before continuing.

**Install and set up:**

```bash
pip install -r requirements.txt      # ~2 minutes

# Windows
copy .env.example .env
# Mac / Linux
cp .env.example .env

alembic upgrade head                 # creates the database file
python -m app.db.seed                # loads demo accounts and sample data

uvicorn app.main:app --reload
```

Leave this window open. You should see:

```
INFO:  Uvicorn running on http://127.0.0.1:8000
```

Check it in a browser: **http://127.0.0.1:8000/docs**

---

## Step 4 — Start the frontend

Open a **second** terminal window. The backend must keep running in the first.

```bash
cd Raise-IQ/frontend
npm install                          # ~3 minutes the first time

# Windows
copy .env.local.example .env.local
# Mac / Linux
cp .env.local.example .env.local

npm run dev
```

Open **http://localhost:3000**

---

## Step 5 — Sign in

| Email | Password | What they can do |
|---|---|---|
| `admin@raiseiq.demo` | `demo-password-123` | Everything |
| `sales@raiseiq.demo` | `demo-password-123` | Enquiries, customers |
| `costing@raiseiq.demo` | `demo-password-123` | Costing, quotations |
| `management@raiseiq.demo` | `demo-password-123` | Approve quotations |
| `production@raiseiq.demo` | `demo-password-123` | Job cards, stock |

The login page lists them — click one to fill the form in.

---

## Step 6 — The 5-minute demo

Sign in as **costing@raiseiq.demo**.

1. **New enquiry** → *Use the example enquiry* → pick a customer → **Create**
2. **Run AI extraction** — watch it pull out EN8, Ø28 mm, 3000 mm, h9, 5 MT,
   each with a confidence score and the customer's own words beside it
3. **Confirm all** → **Save and send to costing**
4. **Feasibility** tab → **Run check**
5. **Costing** tab → **Calculate** — note gross margin and markup shown side by
   side; they are different numbers for the same job
6. **Create quotation** → it says management approval is needed
7. Sign out, sign in as **management@raiseiq.demo**, open the quotation,
   **Approve**
8. **View PDF**
9. **Convert to order**, then sign in as **production@raiseiq.demo** and create
   a **job card**

To see the WhatsApp side, add `RAISEIQ_WHATSAPP_ENABLED=true` to
`backend/.env`, restart the backend, and follow `docs/whatsapp-setup.md`.

---

## Every time after the first

Setup is once. To start it again later:

```bash
# Terminal 1
cd Raise-IQ/backend
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Mac/Linux
uvicorn app.main:app --reload

# Terminal 2
cd Raise-IQ/frontend
npm run dev
```

---

## If something goes wrong

**"python is not recognised"** (Windows)
Python was installed without ticking *Add to PATH*. Reinstall and tick it.

**"uvicorn is not recognised" / "alembic is not recognised"**
The virtual environment is not active. Your prompt must start with `(.venv)`.
Run the activate command again.

**Login says "Cannot reach the RaiseIQ server"**
The backend is not running. Check terminal 1 — it must still show
`Uvicorn running`. Two things to know:
- The backend must stay running the whole time. Closing that window stops it.
- `localhost` and `127.0.0.1` are *different addresses* to a browser. Both are
  allowed by default, so this should not bite you, but it is why the config
  lists both.

**"Port already in use"**
Something else is on that port. Use another one:
```bash
uvicorn app.main:app --port 8001
```
Then change `NEXT_PUBLIC_API_URL` in `frontend/.env.local` to match.

**PowerShell blocks the activate script** (Windows)
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```
Answer `Y`, then try activating again.

**`npm install` fails**
Delete `node_modules` and `package-lock.json`, then run `npm install` again.

**Start completely fresh**
Delete `backend/raiseiq.db`, then re-run `alembic upgrade head` and
`python -m app.db.seed`.

---

## Checking it all works

```bash
cd backend
pytest                  # 381 tests, about 20 seconds
python -m evals.run     # AI extraction evaluation
```

```bash
cd frontend
npm run build           # production build
```

If `pytest` says `381 passed`, the whole backend is working.

---

## One thing to tell him

Everything in the running app is **demonstration data**. The material rates,
plant capabilities, stock levels and customers are placeholders invented to make
the software runnable — they are not Raise Industries' real figures. The app
labels them `DEMO`, and generated quotation PDFs are stamped as demonstration
documents.

`docs/FACTORY_DATA_REQUIRED.md` lists exactly which real values are still
needed.
