# QR Code Cafe Ordering System – OOAD Project (Group 8)

System Analysis and Design group project: a QR-code based ordering system for a cafe
(customers order and pay from their phone; Kitchen, Cashier, Waiter and Manager use staff screens).

## Repository layout

| Path | Contents |
|---|---|
| `report/Group8_Final_Report.docx` | Final report (analysis, design, UI, database) |
| `report/diagrams/sequence/` | PlantUML sources of the sequence diagrams (Chapter 3). Render with `plantuml *.puml`; all files include `common_seq.inc`. |
| `report/diagrams/activity/` | Renderers of the activity diagrams in Figure 3.2 (customer ordering) and Figure 3.3 (kitchen review), in Python; the Figure 3.2 script uses absolute paths |
| `report/diagrams/state/` | Order state machine renderer (Python) |
| `report/diagrams/design/` | Python (Pillow) renderers for the Astah-style Chapter 4 diagrams (package, class, deployment, ERD, screen flows). They were written for the authoring environment and use absolute paths; adjust the paths before running. |
| `report/notes/` | Business decisions, change log and review notes |
| `presentation/Group8_QR_Cafe_Slides.pptx` | Slides (17 + 3 backup), with Vietnamese speaker notes; slide 14 plays the demo video. A PDF copy is next to it. |
| `presentation/Group8_QR_Cafe_Demo.mp4` | Demo video, one order from scan to served (1:26, no sound) |
| `docs/06_team_tasks.md` | **Who builds what now**: remaining tasks per person, rules and checks |
| `ui/` | The system (Django 5.2 + Bootstrap 5 + HTMX + Chart.js, mobile-first). All customer and staff screens, including Manager and Item Availability, use the database |

## Running the system

You need Python 3.12 or newer. On Windows, `instruction.md` has the same steps for PowerShell (in Vietnamese).

```bash
cd ui
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=True             # or copy .env.example to .env, which sets it for you
python manage.py migrate
python manage.py seed_demo           # accounts, tables and menu; prints the staff password
python manage.py seed_orders         # sample orders in every status
python manage.py generate_qr --base-url http://127.0.0.1:8000
python manage.py runserver
```

In a second terminal, keep `python manage.py run_jobs` running (cancels unpaid orders, frees idle tables, assigns Waiters).

- Customer: open the picture `ui/qr_codes/table_01.png` and scan it, or open its address (`/t/<code>/`).
- Staff: <http://127.0.0.1:8000/staff/login/> with `kitchen.tuan`, `cashier.minh`, `waiter.lan` or `manager.hoa` (`seed_orders` also creates a second Waiter, `waiter.khoa`).
- Use a separate browser window (private window) for each role, because one browser keeps one login.
- Fresh orders: `python manage.py seed_orders --reset`. **This deletes all orders in the selected database.**
- Tests: `python manage.py test`.
- MySQL 8: `pip install -r requirements-mysql.txt` and the `DB_...` settings in `docs/05_mvp_runbook.md`.

## Access from other devices

| Who needs access | How |
|---|---|
| Only this computer | The steps above (`http://127.0.0.1:8000`) |
| Phones on the same Wi-Fi | Add the computer's IP to `DJANGO_ALLOWED_HOSTS`, run `generate_qr --base-url http://<ip>:8000` and `runserver 0.0.0.0:8000` (`instruction.md`, section 3) |
| Anyone on the Internet | Cloudflare Quick Tunnel with `DJANGO_DEBUG=False` and strong passwords (`instruction.md`, section 6) |

For a public demo, never leave debug on or keep a test password: anyone with the link reaches the staff login page.

Front-end libraries are vendored in `ui/static/vendor/`; `package.json` only records their versions.
Screenshots for the report are produced with Playwright via `ui/tools/shoot.js`.

Without `DJANGO_DEBUG=True`, the system starts only if `DJANGO_SECRET_KEY` is set.
