# AI Interviewer

AI Interviewer is a Streamlit application for personalized interview practice. It extracts resume text, creates role-specific questions with Groq, supports text and Beyond Presence video interviews, and produces an interview scorecard.

## Features

- Product landing page
- Account registration and login
- Guest demo mode
- Secure password hashing with PBKDF2
- PDF resume parsing
- Three AI-generated interview questions
- Three-question text or video interview
- Resume-fit and answer scoring
- Recent signed-in interview history
- Responsive Streamlit interface

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Add real values to `.env`:

```env
GROQ_API_KEY=your_real_groq_key
BEY_API_KEY=your_real_beyond_presence_key
```

Run:

```bash
streamlit run app.py
```

Open the local URL shown by Streamlit.

## Environment configuration

The app accepts API keys from `.env` or Streamlit secrets.

For Streamlit Community Cloud, add:

```toml
GROQ_API_KEY = "..."
BEY_API_KEY = "..."
```

Never commit `.env`, `.streamlit/secrets.toml`, `users.db`, or real API keys.

## Data and privacy

- Resume text is sent to Groq to create questions and score answers.
- Resume text is not written to disk by the application.
- Interview answers and scorecards are kept in temporary Streamlit session state.
- Signed-in account information and recent scorecards are stored in `users.db`.
- Video transcripts are retrieved from Beyond Presence.
- Before a public commercial launch, replace SQLite with a managed database and add legal terms, privacy, deletion, retention, consent, and billing policies.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Docker

```bash
docker build -t ai-interviewer .
docker run --rm -p 8501:8501 --env-file .env ai-interviewer
```

## Production configuration

Set `DATABASE_URL` to a PostgreSQL URL for managed persistence. When omitted, the app uses local `users.db`.

Set `AUTH_SECRET` to a long random value. Configure SMTP and `APP_BASE_URL` to deliver password-reset links.

Configure `DAILY_INTERVIEW_LIMIT` to control usage; the default is five interviews per account or browser session per day.

## Public launch checklist

- Set `APP_ENV=production` and deploy over HTTPS.
- Configure managed PostgreSQL through `DATABASE_URL`.
- Set a random `AUTH_SECRET` and rotate provider keys if previously exposed.
- Configure SMTP credentials for password reset and email verification.
- Configure a Stripe Payment Link through `STRIPE_PAYMENT_LINK`.
- Optionally set `DEFAULT_PAID_EMAILS` for manual premium access during beta.
- Configure provider quotas and application uptime monitoring.
- Review and publish jurisdiction-specific privacy and terms pages.
- Run database backups and test account deletion before launch.

## Production notes

The current implementation is suitable for a private MVP. A public commercial deployment should additionally add:

- Managed PostgreSQL or equivalent database
- HTTPS and secure secret management
- Password reset and email verification
- Session expiration and account deletion
- Usage limits, subscription/billing, and refund handling
- Audit logs and monitoring
- Privacy and terms pages
- API-provider fallback and quota monitoring
- Automated deployment and backups
# ai-interviewer
