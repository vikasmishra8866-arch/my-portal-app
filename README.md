# ⚡ OSINT Cyber Operations Dashboard

An ultra-premium, high-tech OSINT Intelligence Terminal built with FastAPI and modern Cyberpunk UI/UX aesthetics.

> **MANAGED BY - VIKAS MISHRA**

---

## 🛡️ Core Features
* **Terminal Access Gatekeeper:** PIN Secured Authentication System (`9696159863`).
* **Interactive Cyber Audio Engine:** Real-time Web Audio FX (Keypress, Scanners, Warning Alarms).
* **Anti-Inspection Layer:** Context Menu (Right Click) and F12/Inspect shortcuts strictly blocked.
* **Dual-Server Vehicle Intel Engine:**
  * **Server Alpha:** `cjpindia API` Proxy
  * **Server Beta:** `cjpen API` Proxy
* **Public OSINT Modules:** Bank IFSC Lookup, IP Geolocation Recon, Email Format Analysis.
* **Auto Error Handling:** High-contrast Amber/Red alert warning on data null / API CORS timeouts with a **10-Second Wait Cooldown**.
* **Real-time Notifications:** Automated Telegram Bot alerts on access & scan events.

---

## 🚀 Deployment Instructions (Render)
1. Fork / Push this repository to GitHub.
2. Connect to **Render.com** as a **New Web Service**.
3. Set Build Command: `pip install -r requirements.txt`
4. Set Start Command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Configure Environment Variables:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `MONGO_URI`

---
© All Rights Reserved | Made with ❤️ by Vikas Mishra
