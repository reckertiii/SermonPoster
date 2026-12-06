# GCF Sermon Poster

A self-hosted TrueNAS SCALE web application for **Grace Christian Fellowship Cortland** to publish weekly sermons in one workflow:

1. **YouTube Upload (YouTube Data API v3):** Resumable multi-GB video upload, custom thumbnail upload, live playlist sync & inline playlist creation, and formatted title/description generation.
2. **Nucleus Sermons Publish (`app.nucleus.church` via Playwright):** Headless Chromium automation that fills sermon metadata, speaker, series, YouTube URL, audio file, and optional thumbnail, with debug screenshots and a **Retry Nucleus Only** button if anything ever needs adjustment.
3. **TrueNAS Archive:** Moves and renames both the sermon video and audio into `/archive/YYYY/YYYY-MM-DD - Sermon Title/`.

---

## 1. TrueNAS SCALE Deployment ("Install via YAML")

1. Create three datasets on your TrueNAS pool (adjust pool/path names as needed):
   - `/mnt/tank/apps/sermon-poster/config` — SQLite DB, encrypted credentials, debug screenshots, and `nucleus_selectors.json`
   - `/mnt/tank/media/sermons/incoming` — Optional SMB share where volunteers drop Sunday video/audio files
   - `/mnt/tank/media/sermons/archive` — Permanent organized sermon archive
2. **Pre-built Docker image (GitHub Actions + GHCR):** Pushing to `main` automatically runs `pytest` + the frontend TypeScript/Vite build and publishes `ghcr.io/reckertiii/sermonposter:latest` via [`.github/workflows/docker-publish.yml`](.github/workflows/docker-publish.yml).
   - **Important:** Make sure the `sermonposter` package visibility under your GitHub Packages settings is set to **Public** (or log into `ghcr.io` on TrueNAS) so TrueNAS SCALE can pull `ghcr.io/reckertiii/sermonposter:latest` cleanly.
   - *(Optional local build)*: You can also build directly from source with `docker build -t gcf-sermon-poster:latest .`.
3. In TrueNAS SCALE UI, go to **Apps → Discover Apps → Custom App (Install via YAML)** and paste [`docker-compose.yml`](docker-compose.yml), updating the volume paths and `APP_SECRET_KEY` / default passwords.
4. Keep `shm_size: "1gb"` in the YAML so headless Chromium has sufficient shared memory.
5. Open `http://<truenas-ip>:8080` and sign in as `admin` (default password from `DEFAULT_ADMIN_PASSWORD`), then immediately update both `admin` and `volunteer` passwords under **Admin Settings → Passwords**.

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
