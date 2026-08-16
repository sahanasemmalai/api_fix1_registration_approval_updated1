# EduFlow — Education Management Portal + Geo-Fenced Attendance

This project upgrades the original Geo-Fenced Attendance System into an Education Management Portal with integrated academic workflows and an explainable AI insight layer.

## Current phase: 2.1 (pre-database finalization)

The application layer is ready to validate **before the SQL/database step**.

### Included

- Public Home / Courses / Contact navigation
- Student, Staff and Admin role-based login
- Student dashboard with geo-verified Punch In / Punch Out
- Attendance history and CSV reporting
- Course catalog, search, filtering and enrollment
- Assignments and student submissions
- Exams and grades
- Staff academic management
- Admin user management
- Campus geofence configuration
- Student performance table with risk labels
- AI student profiles for Admin/Staff
- AI Study Coach for students
- Explainable risk scoring from attendance + grades + enrollment
- Responsive mobile layout
- Server-side authorization checks

## What was improved after Phase 2

1. **AI Insights is now actually usable for Admin/Staff.** Select a student from the Students page or AI Insights page and load the student's live analytics.
2. **Student assignment submission is protected server-side.** A student must be actively enrolled in the assignment's course.
3. **Course creation validates the selected teacher.** Admins cannot assign a course to a non-staff/inactive account.
4. **Course seat validation** prevents creating a course with zero/negative capacity.
5. **Staff course cards no longer show a misleading student enrollment button.**
6. **Assignment submission UI** now prevents empty submissions and correctly represents an existing submission.
7. **Staff navigation now includes AI Insights.**
8. **Responsive polish** was added for the new AI selector and student action controls.

## Database step — do this LAST

Do not start with the database. First confirm the application files are present and the frontend/backend dependencies can be installed.

When you are ready for the final database step:

```powershell
# 1. Create the database/tables
# Run schema.sql in MySQL Workbench

# 2. Configure environment
copy .env.example .env
# Edit DB_PASSWORD and any other values you need

# 3. Seed demo data
python seed_admin.py
```

The schema already contains the tables required by the current application. No additional SQL migration is required for the Phase 2.1 application changes above.

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Admin | `admin@college.local` | `admin123` |
| Staff | `staff@college.local` | `staff123` |
| Student | `student@college.local` | `student123` |
| Student | `priya@college.local` | `student123` |
| Student | `arun@college.local` | `student123` |

## Run backend (required before the frontend)

The React app calls `/api/*`, and Vite forwards those requests to Flask at `http://127.0.0.1:5000`.
If Flask is not running, the browser will show `ECONNREFUSED 127.0.0.1:5000` for endpoints such as `/api/me` and `/api/login`.

### Easiest Windows method

Double-click:

```text
start_backend.bat
```

Or use PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

You should see Flask listening on:

```text
http://127.0.0.1:5000
```

Keep this terminal running.

### Verify the API

Open this in your browser before opening the React app:

```text
http://127.0.0.1:5000/api/health
```

If MySQL is configured and available, it should return `\"ok\": true`.
If it returns a database error, start/configure MySQL and then retry.

## Run frontend

Open a **second terminal** and run:

```powershell
npm install
npm run dev
```

Or double-click:

```text
start_frontend.bat
```

The frontend is available at `http://localhost:5173/`. Vite proxies `/api` requests to Flask at `http://127.0.0.1:5000`.

## Important GPS behavior

- Browser geolocation is requested from the frontend.
- The frontend shows a preliminary distance/status.
- The Flask backend independently calculates the distance from the configured campus.
- Attendance is rejected if the GPS accuracy is too poor or the user is outside the configured radius.
- Both Punch In and Punch Out require a valid campus location.

## AI layer

The current AI layer is intentionally local and explainable. It uses:

- attendance completion rate
- average exam grade
- active course count

It produces:

- 0–100 risk score
- weak-performance signals
- recommended next actions

This keeps the demo independent of external AI APIs. A trained ML model or LLM can be connected later without changing the main academic workflow.

## Architecture

```text
React + Vite
     ↓
Flask REST API
     ↓
MySQL
     ↓
Academic + Attendance + AI Insight data
```

## Final production upgrades after database validation

- Real ML student-risk model
- Timetable/classroom management
- Teacher-to-class authorization
- PDF academic reports
- Notifications/email
- Parent portal
- Audit logs and device/session controls
- Optional face verification
- HTTPS + secure production cookies
- Cloud deployment
