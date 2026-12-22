# QR Code Cafe Ordering System – OOAD Project (Group 8)

System Analysis and Design group project: a QR-code based ordering system for a cafe
(customers order and pay from their phone; Kitchen, Cashier, Waiter and Manager use staff screens).

## Repository layout

| Path | Contents |
|---|---|
| `report/Group8_Final_Report.docx` | Final report (analysis, design, UI, database) |
| `report/diagrams/sequence/` | PlantUML sources of the sequence diagrams (Chapter 3). Render with `plantuml *.puml`; all files include `common_seq.inc`. |
| `report/diagrams/activity/` | Renderer of the customer ordering activity diagram, Figure 3.2 (Python, absolute paths) |
| `report/diagrams/state/` | Order state machine renderer (Python) |
| `report/diagrams/design/` | Python (Pillow) renderers for the Astah-style Chapter 4 diagrams (package, class, deployment, ERD, screen flows). They were written for the authoring environment and use absolute paths; adjust the paths before running. |
| `report/notes/` | Business decisions, change log and review notes |
| `ui/` | Clickable UI prototype (Django 5.2 + Bootstrap 5 + HTMX + Chart.js, mobile-first) used for the report's UI figures |

## Running the UI prototype

```bash
cd ui
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

Pages use mock data (`config/mock_data.py`); no database setup is needed.

- Customer flow (phone): <http://127.0.0.1:8000/t/demo/> (QR link) → contact info → menu → cart → payment → tracking. `/t/demo/?demo=locked` shows the "Table in use" screen.
- Staff screens: <http://127.0.0.1:8000/staff/login/> (Kitchen, Cashier, Waiter) and `/staff/manage/` (Manager).

Front-end libraries are vendored in `ui/static/vendor/`; `package.json` only records their versions.
Screenshots for the report are produced with Playwright via `ui/tools/shoot.js`.

Set `DJANGO_SECRET_KEY` in the environment for anything beyond local demo use.
