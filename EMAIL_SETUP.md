# Email Alert System — Setup Guide

The TrafficSense email alert system notifies administrators when an edge device goes offline. Configuration is stored in a `.env` file in the project root, so it persists across terminal sessions and server restarts.

---

## Step 1 — Generate a Gmail App Password

> **Why?** Gmail blocks direct login from scripts. App Passwords are special 16-character tokens that allow app-level access without exposing your main account password.

1. Go to your Google Account: [https://myaccount.google.com](https://myaccount.google.com)
2. Navigate to **Security → 2-Step Verification** and enable it (required).
3. Go to **Security → App Passwords**.
4. Under *Select app*, choose **Mail**. Under *Select device*, choose **Other** and type `TrafficSense`.
5. Click **Generate**. Copy the 16-character password shown.

---

## Step 2 — Fill in the `.env` File

Open the `.env` file in the project root and replace the placeholder values:

```env
EMAIL_SENDER=your_gmail_address@gmail.com
EMAIL_PASSWORD=your_16_char_app_password
EMAIL_RECEIVER=admin_who_receives_alerts@gmail.com
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
```

> **Important:** Never commit your `.env` file to version control. It is already listed in `.gitignore`.

---

## Step 3 — Install Dependencies

```bash
pip install python-dotenv
```

Or install all project dependencies at once:

```bash
pip install -r requirements.txt
```

---

## Step 4 — Start the FastAPI Server

```bash
uvicorn cloud.api:app --host 0.0.0.0 --port 8000 --reload
```

On startup you will see one of the following log lines:

```
Email alert system configured successfully.
```

or

```
Email alert system missing configuration. Missing keys: EMAIL_SENDER, ...
```

If you see the missing configuration warning, double-check your `.env` values.

---

## Step 5 — Test the Email Endpoint

Send a POST request to verify the full email pipeline:

**Using curl:**
```bash
curl -X POST http://localhost:8000/test-email
```

**Using the Swagger UI:**
1. Open [http://localhost:8000/docs](http://localhost:8000/docs) in your browser.
2. Find the `POST /test-email` endpoint and click **Try it out → Execute**.

**Expected success response:**
```json
{
  "status": "success",
  "message": "Test email sent successfully."
}
```

Check your `EMAIL_RECEIVER` inbox for the test message.

---

## Troubleshooting

| Problem | Solution |
|---|---|
| `Failed to send test email` | Check that `EMAIL_SENDER`, `EMAIL_PASSWORD`, and `EMAIL_RECEIVER` are set correctly in `.env` |
| `Email credentials not fully configured` (in logs) | The `.env` file is missing or has empty values |
| Gmail rejects login | Make sure you are using an **App Password**, not your regular Gmail password |
| No `.env` file found | Create it in the project root (same folder as `main.py`) |
