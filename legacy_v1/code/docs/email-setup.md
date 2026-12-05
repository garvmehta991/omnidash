# Gmail & Inbox Event Connector Setup Guide (Phase 6)

OmniDash includes an event connector that scans recent emails for deadlines, exams, lab submissions, and internship/interview announcements, surfacing them as one-tap candidate rows directly on your Dashboard.

---

## 1. Connection Methods

OmniDash supports two connection modes:
1. **Google App Password via IMAP SSL (Recommended)**: Takes 2 minutes to set up. Requires zero Google Cloud Console configuration and works with personal or university Google accounts.
2. **Google Cloud OAuth 2.0**: Official REST API connection using `credentials.json` with read-only scopes.

---

## 2. Method A: Google App Password via IMAP (Recommended)

### Step 2.1: Generate an App Password
1. Navigate to your [Google Account Security Settings](https://myaccount.google.com/security).
2. Ensure **2-Step Verification** is enabled.
3. Search for **App passwords** (or visit [https://myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)).
4. Create an app password:
   - App name: `OmniDash`
5. Google will display a 16-character passcode (e.g., `abcd efgh ijkl mnop`). Copy it.

### Step 2.2: Connect in OmniDash
1. On the OmniDash Dashboard, locate the **Inbox** panel.
2. Click the **⚙ Settings** icon in the Inbox panel header.
3. Enter your Gmail address (e.g. `garvmehta441@gmail.com`) and paste the 16-character App Password.
4. Click **Connect & Test**.
5. OmniDash will immediately connect over SSL (`imap.gmail.com:993`), test connectivity, and trigger an initial sync of the last 7 days.

---

## 3. Method B: Google Cloud OAuth 2.0 Setup

If you prefer using official Google OAuth tokens:

### Step 3.1: Create Project & Enable Gmail API
1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project named `OmniDash-Inbox`.
3. In **APIs & Services** > **Library**, search for and enable the **Gmail API**.

### Step 3.2: Configure OAuth Consent Screen & Scopes
1. In **APIs & Services** > **OAuth consent screen**, select **External**.
2. Set App name to `OmniDash` and input your email.
3. Under **Scopes**, add only:
   - `https://www.googleapis.com/auth/gmail.readonly` (Strictly read-only; OmniDash cannot send, alter, or delete emails).
4. Under **Test users**, add your Gmail address.

### Step 3.3: Create Credentials
1. Go to **APIs & Services** > **Credentials** > **Create Credentials** > **OAuth client ID**.
2. Select **Web application** and add authorized redirect URI:
   - `http://localhost:5000/api/inbox/auth/callback`
   - `http://127.0.0.1:5000/api/inbox/auth/callback`
3. Download the client secret JSON file and save it as `credentials.json` in the `omnidash/` root directory (gitignored).
4. Visit `http://localhost:5000/api/inbox/auth/url` in your browser to authorize access.

---

## 4. How Heuristic Event Extraction Works

Every sync scans for recent event announcements using an academic filter:
```text
after:<7d_ago> (deadline OR exam OR submission OR test OR quiz OR assignment OR intern OR interview OR oa OR shortlist)
```

For each matching email:
1. **Course Code Mapping**: Matches subjects and body content against registered courses (e.g. `MSO-103`, `CSC-203`, `CST-107`, `MAB-103`).
2. **Date Parser**: Identifies explicit deadlines (e.g. `tomorrow 5pm`, `Friday 23:59`, `15 Nov 14:00`).
3. **Deduplication**: Uses Gmail `msg_id` to ensure identical messages are never duplicated.
4. **Clean Triage**:
   - **`+ Schedule`**: Converts the candidate into an active academic deadline with 1 click.
   - **`Preview`**: Opens the email content in an in-browser preview modal.
   - **`✕`**: Dismisses unwanted announcements.
