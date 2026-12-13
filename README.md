# GCF Sermon Poster

A self-hosted TrueNAS SCALE web application for **Grace Christian Fellowship Cortland** to publish weekly sermons in one workflow:

1. **YouTube Upload (YouTube Data API v3):** Resumable multi-GB video upload, custom thumbnail upload, live playlist sync & inline playlist creation, and formatted title/description generation.
2. **Nucleus Sermons Publish (`app.nucleus.church` via Playwright):** Headless Chromium automation that walks the Nucleus creation wizard (Title, Description, multiple Speakers entered as plain names, Date & Service Time, Privacy, Playlist & Position) and fills Sermon Info & Media (YouTube Video URL, Audio file, Thumbnail, Include in Podcast, structured Bible Scripture references, Topics), then confirms **Publish**, with debug screenshots and a **Retry Nucleus Only** button.
3. **Server Archive (Local or SMB):** Saves uploaded video (`.mp4`/`.mov`), audio (`.m4a`/`.mp3`), and optional thumbnail images directly from your computer into separate **Video**, **Audio**, and optional **Thumbnail** archive folders using `<Folder>/YYYY/YYYY-MM-DD - Sermon Title.<ext>`.

---

## 1. TrueNAS SCALE Deployment ("Install via YAML")

1. Pick your TrueNAS storage pool (for example `main`, where your apps live under `/mnt/main/apps`):
   - Mount `/mnt/main/apps/sermon-poster/config:/config` (stores SQLite DB, encrypted credentials, debug screenshots, and `nucleus_selectors.json`).
   - Mount `/mnt/main:/storage/main` (and optionally any second pool like `/mnt/media:/storage/media`) so you can browse, create, and switch your **Incoming** and **Archive** folders directly inside **Admin Settings → Storage Pools & Folders** without editing the TrueNAS YAML again.
2. **Pre-built Docker image (GitHub Actions + GHCR):** Pushing to `main` automatically runs `pytest` + the frontend TypeScript/Vite build and publishes `ghcr.io/reckertiii/sermonposter:latest` via [`.github/workflows/docker-publish.yml`](.github/workflows/docker-publish.yml).
   - **Important:** Make sure the `sermonposter` package visibility under your GitHub Packages settings is set to **Public** (or log into `ghcr.io` on TrueNAS) so TrueNAS SCALE can pull `ghcr.io/reckertiii/sermonposter:latest` cleanly.
   - *(Optional local build)*: You can also build directly from source with `docker build -t gcf-sermon-poster:latest .`.
3. In TrueNAS SCALE UI, go to **Apps → Discover Apps → Custom App (Install via YAML)** and paste [`docker-compose.yml`](docker-compose.yml), updating the pool mounts, port (e.g., `8080:8080` or `9081:8080`), and `APP_SECRET_KEY` / default passwords (avoid unescaped `$` signs in YAML values, or escape as `$$`).
4. Keep `shm_size: "1gb"` in the YAML so headless Chromium has sufficient shared memory.
5. Open `http://<truenas-ip>:8080` (or your chosen host port) and sign in as `admin` (default password from `DEFAULT_ADMIN_PASSWORD`), then immediately manage users and update passwords under **Admin Settings → Users & Passwords**, configure **Speakers** (with optional YouTube titles like `Pastor` kept separate from plain Nucleus names), and verify your **Incoming** / **Archive** folders (Local/Pool or SMB share) under **Admin Settings → Storage (Local & SMB)**.

---

## Key Admin Features

- **Local & SMB Storage (Separate Video / Audio / Thumbnail Archives):** Under **Admin Settings → Storage (Local & SMB)**, configure separate archive destinations for **Video**, **Audio**, and optional **Thumbnail** files on either mounted TrueNAS pool folders or directly on an SMB network share (with connection testing, folder browsing, and subfolder creation). Uploading from the local computer is the default on the Upload Sermon form, with `.m4a` and `.mp3` audio support.
- **Speaker Titles vs. Nucleus Names:** Under **Admin Settings → Speakers**, assign an optional title (e.g., `Pastor`, `Dr.`) alongside each speaker's plain name. YouTube descriptions include the full `Title + Name`, while Nucleus automation receives only the plain `Name`.
- **Users & Passwords:** Under **Admin Settings → Users & Passwords**, admins can create new `admin` or `volunteer` accounts, change roles, reset passwords, and delete accounts.

---

## 2. Google Cloud & YouTube Data API Setup

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project and enable **YouTube Data API v3**.
2. Configure the **OAuth consent screen** (External or Internal) and add your church YouTube Google account as a Test User if in Testing mode.
3. Create **OAuth 2.0 Client ID** credentials (**Web application**).
   - Add authorized redirect URIs:
     - `http://localhost` (works on any LAN deployment via the **Connect via localhost Code** option)
     - Plus `https://your-sermon-domain/api/youtube/callback` if using a reverse proxy with `PUBLIC_BASE_URL`
4. In **GCF Sermon Poster → Admin Settings → YouTube & Template**, paste the Client ID and Client Secret, save, and click **Connect via localhost Code** (or **Connect YouTube** if using `PUBLIC_BASE_URL`).
5. **About Public Visibility (Google API Audit):** Google Cloud apps created after July 2020 have API-uploaded videos locked to **Private** until approved via Google's **YouTube API Compliance Audit**. Until audited, leave visibility as **Private** and click the 1-click **Open in YouTube Studio** link after upload to toggle Public.

---

## 3. First-Time Nucleus Setup & Selector Verification

1. Open **Admin Settings → Nucleus & Selectors**.
2. Enter your Nucleus login email and password (no 2FA) and click **Save Nucleus Config**.
3. Click **Test Nucleus Login** to verify headless Chromium logs into `app.nucleus.church` and inspect the screenshot.
4. Click **Inspect Create Sermon Form** to capture a screenshot and table of every input/dropdown/button on Nucleus's Create Sermon screen, then adjust any CSS/Playwright selectors in `nucleus_selectors.json` right from the browser UI without rebuilding the container.

---

## Local Development & Tests

Backend (`uv`):
```bash
cd backend
uv venv --python 3.12
uv pip install -e ".[dev]"
uv run pytest -v
```

Frontend:
```bash
cd frontend
npm install
npm run build
```
