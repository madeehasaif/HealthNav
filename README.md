# HealthNav – Smart Hospital Navigation & Recommendation System

## About
HealthNav is a web-based healthcare platform that helps patients find hospitals and doctors, explore medical services, compare prices, and read reviews. It provides separate portals for patients, doctors, hospitals, and administrators.

## Key Features

- **Patient Portal:** Search hospitals and doctors, filter results, compare service prices, and manage reviews.
- **Doctor Portal:** Register, submit credentials, and manage profiles and hospital affiliations.
- **Hospital Portal:** Manage hospital details, doctors, departments, facilities, and service pricing.
- **Admin Portal:** Verify hospitals, manage approvals, and moderate reported reviews.
- **Additional Features:** Email notifications, password reset, and account status management.

## Technologies Used
- **Frontend:** HTML, CSS, JavaScript
- **Backend:** Python, Django
- **Database:** MySQL
- **Tools:** VS Code, MySQL Workbench

## Project Structure

```text
healthnav/
├── accounts/
├── core/
├── doctors/
├── hospitals/
├── patients/
├── reviews/
├── services/
├── static/
├── templates/
├── manage.py
├── requirements.txt
├── database_setup.sql
└── .env.example
```

## Installation & Setup

1. Clone or download the repository.
2. Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Configure the `.env` file with your MySQL database credentials.
5. Create the database using `database_setup.sql`.
6. Run migrations and load demo data:

```bash
python manage.py migrate
python manage.py seed_demo
```

7. Start the development server:

```bash
python manage.py runserver
```

8. Open `http://127.0.0.1:8000/` in your browser.

## Demo Login Credentials

All demo accounts use the password:

`HealthNav@2026`

| Portal | Email |
|---|---|
| Admin | admin@healthnav.demo |
| Patient | patient@healthnav.demo |
| Hospital | hospital@healthnav.demo |
| Doctor | arjun@healthnav.demo |

## Testing

The project includes automated tests for its main features and workflows. **93 tests passed** in the latest test run.

## Future Enhancements
- Online appointment booking
- Map-based hospital navigation
- More advanced hospital recommendations
- Improved analytics and reporting

---

**Note:** This is an academic project developed for learning and demonstration purposes. Configure your own database and email settings before running it.