# Gmail Event Connector Setup Guide (Phase 6)

OmniDash includes a read-only Gmail event reader that scans recent emails for deadline, exam, submission, and internship/interview announcements, and surfaces them as one-tap "Save to Schedule" candidate rows directly on your Dashboard.

---

## 1. Security & Privacy Guarantees

- **Strictly Read-Only Scope**: OmniDash requests only `https://www.googleapis.com/auth/gmail.readonly`. It **never** requests permissions to send, delete, trash, or modify your emails.
- **Local SQLite Token Storage**: OAuth tokens and candidate items are stored exclusively in your local `omnidash.db` SQLite database (table `inbox_tokens` and `inbox_items`). No data is sent to third-party servers.
- **Single-User Local Control**: Tokens can be disconnected or deleted at any time.

---

## 2. Google Cloud Console Setup

### Step 2.1: Create a Project
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Click the project dropdown at the top and click **New Project**.
3. Name it `OmniDash-Inbox` and click **Create**.

### Step 2.2: Enable the Gmail API
1. In the navigation menu, select **APIs & Services** > **Library**.
2. Search for **Gmail API**.
3. Click on **Gmail API** and click **Enable**.

### Step 2.3: Configure OAuth Consent Screen
1. Go to **APIs & Services** > **OAuth consent screen**.
2. Select **External** and click **Create**.
3. Fill in:
   - **App name**: `OmniDash`
   - **User support email**: your Gmail address
   - **Developer contact email**: your Gmail address
4. Click **Save and Continue**.
5. Under **Scopes**, click **Add or Remove Scopes**:
   - Filter or select: `https://www.googleapis.com/auth/gmail.readonly` (Read all resources and their metadata).
   - Click **Update** and then **Save and Continue**.
6. Under **Test users**:
   - Click **Add Users** and enter your personal Gmail address.
   - Click **Save and Continue**.

### Step 2.4: Create OAuth 2.0 Client ID Credentials
1. Go to **APIs & Services** > **Credentials**.
2. Click **Create Credentials** > **OAuth client ID**.
3. Select **Application type**: **Web application**.
4. Name: `OmniDash Web Client`.
5. Under **Authorized redirect URIs**, add:
   - `http://localhost:5000/api/inbox/auth/callback`
   - `http://127.0.0.1:5000/api/inbox/auth/callback`
   - (Optional: your Tailscale MagicDNS URL e.g. `http://<your-tailscale-node>:5000/api/inbox/auth/callback`)
6. Click **Create**.
7. Download the client secret JSON file and save it as `credentials.json` (or `client_secret.json`) in your `omnidash/` root directory (this file is gitignored).

---

## 3. Connecting Gmail to OmniDash

1. Start OmniDash:
   ```bash
   ./venv/bin/python app.py
   ```
2. In your browser, open:
   ```
   http://localhost:5000/api/inbox/auth/url
   ```
   This returns the OAuth authorization URL. Open that URL, sign in with your test user Gmail account, and grant read-only access.
3. Google will redirect back to `/api/inbox/auth/callback`, which saves your tokens into SQLite and runs an initial sync.
4. You are redirected to `/` (Dashboard).

---

## 4. How Event Extraction Works

Every sync runs a targeted Gmail search query for the last 7 days:
```
after:<7d_ago> (deadline OR exam OR submission OR test OR quiz OR assignment OR intern OR interview OR oa OR shortlist)
```

For each matching message:
1. Message subject and snippet are extracted.
2. The heuristic parser searches for course codes (e.g. `MSO-103`, `CSC-203`) and date indicators (e.g. `tomorrow 5pm`, `Friday 23:59`, `15 Oct`).
3. Candidates are stored in `inbox_items` (status: `pending`), deduplicated by Gmail `msg_id`.
4. When pending candidates exist, a calm **"Inbox (N)"** panel appears on the Dashboard:
   - **[Save to Schedule]**: Converts the candidate into an academic deadline and marks it saved.
   - **[Dismiss]**: Clears the candidate from the list.
5. Once all candidates are acted upon, the panel disappears completely, maintaining a clutter-free dashboard.
