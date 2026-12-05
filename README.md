# HealthGuide

HealthGuide is a health information support application developed by the Minions team.

## 1. Team

- **Team Lead / Backend Developer:** Project Lead
- **AI Developer:** Exora
- **Frontend Developer:** Thiên Minh

## 2. Technology Stack

### Backend

- Python
- FastAPI
- SQLAlchemy
- MySQL
- Google Gemini API

### Frontend

- HTML
- CSS
- JavaScript
- Live Server (VS Code)

## 3. Requirements

Install the following software before running the project:

- Python 3.13.x
- MySQL 5.7.44 or compatible version
- Git
- Visual Studio Code
- Live Server extension for VS Code

## 4. Clone the Repository

```bash
git clone -b data-cleaning-delivery https://github.com/giosepnguyen/minions.git
cd minions
```

## 5. Backend Setup

Open a terminal in the backend directory:

```bash
cd web/backend
```

### Create a virtual environment

```bash
python -m venv venv
```

Activate it on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```
The backend dependencies are managed through `requirements.txt`.
### Configure environment variables

Copy the example file:

```powershell
Copy-Item .env.example .env
```

Open `web/backend/.env` and configure your own values:

```dotenv
DB_USER=your_mysql_username
DB_PASSWORD=your_mysql_password
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=your_database_name

GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

**Important:**

- Never commit `.env` to GitHub.
- Each developer must use their own Gemini API key.
- Never share database passwords or API keys in source code or chat.

## 6. Database Setup

Each developer needs a local MySQL database.

1. Install and start MySQL.
2. Create the database specified by `DB_NAME`.
3. Import the database schema and required data.
4. Ensure the credentials in `.env` match the local MySQL configuration.

**Note:** The Git repository does not include the MySQL database or its backup. Contact the team lead for the approved database setup files and instructions.

## 7. Run the Backend

From `web/backend`, activate the virtual environment if it is not already active.

Run:

```bash
uvicorn main:app --reload
```

Backend URL:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

## 8. Run the Frontend

1. Open the `web` folder in VS Code.
2. Open `index.html`.
3. Right-click and select **Open with Live Server**.

Frontend URL:

```text
http://127.0.0.1:5500
```

Keep the backend running while using the frontend.

## 9. Git Workflow

Before starting work:

```bash
git pull origin data-cleaning-delivery
```

After making changes:

```bash
git status
git add .
git commit -m "Describe your changes"
git push origin data-cleaning-delivery
```

Do not commit:

- `.env` files
- Virtual environments
- Database backups containing sensitive data
- Temporary files and generated logs

## 10. Important Notes

- Frontend and backend are currently configured for local development.
- Each developer must configure their own database and API credentials.
- AI-generated health information is for informational support and is not a medically validated diagnosis.
