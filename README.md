# MB Provision — MVP (តេស្ត៖ ដំឡើង Telegram)

```
[កុំព្យូទ័របញ្ជា]  server/  → http://<IP>:8000  (តារាងកុំព្យូទ័រ)
        ▲  poll រៀងរាល់ 3 វិនាទី (LAN)
[កុំព្យូទ័រអតិថិជន] agent/  → ចុះឈ្មោះ, ទទួល job, ដំឡើង, ផ្ញើ log
```

## 1. កុំព្យូទ័របញ្ជា (Server)
1. ដំឡើង Python 3.10 ឡើងទៅ
2. កែ `MB_AGENT_TOKEN` នៅក្នុង `server/run_server.bat` ទៅជាពាក្យសម្ងាត់ផ្ទាល់ខ្លួន
3. ចុចពីរដងលើ `run_server.bat`
4. បើក browser: `http://localhost:8000`
5. រក IP កុំព្យូទ័រនេះ៖ `ipconfig` → IPv4 (ឧ. `192.168.1.10`)
6. Windows Firewall៖ អនុញ្ញាត port **8000** (Private network)

## 2. កុំព្យូទ័រអតិថិជន (Agent)
កែ `agent/agent_config.json` ឲ្យ `server` = IP កុំព្យូទ័របញ្ជា ហើយ `token` ដូចនឹង server។

**តេស្តសិន (មិនដំឡើងអ្វីទាំងអស់):** `run_agent_test.bat`

**ប្រើពិត:**
- មាន Python ស្រាប់៖ `python agent.py` (បើក CMD ជា Administrator)
- គ្មាន Python៖ build ម្តងលើម៉ាស៊ីនរបស់បង `build_agent.bat` → ចម្លង `dist\mb-agent.exe` + `dist\agent_config.json` ទៅម៉ាស៊ីនអតិថិជន → ចុចពីរដង

## 3. ដំឡើង Telegram
Dashboard → ម៉ាស៊ីនត្រូវតែ **Online** → **Run task** (ឬជ្រើសច្រើនគ្រឿង → **Run on selected**) → ចុច **Logs** ដើម្បីមើលលទ្ធផល

Agent ប្រើ `winget install --id Telegram.TelegramDesktop`។ បើបានដំឡើងរួចហើយ វារំលង។

មានជម្រើស ២ ក្នុង dropdown៖
- **Install Telegram (winget, internet)** — ទាញពី internet តាម winget
- **Install Telegram (file from server)** — ទាញ installer ពី server (LAN) មិនចាំបាច់ internet/winget។
  ដាក់ file `tsetup-x64.x.y.z.exe` (ពី https://desktop.telegram.org) ក្នុង `server/packages/telegram/` → refresh dashboard។
  Server ផ្ញើ file ថ្មីបំផុតក្នុង folder ហើយ agent ពិនិត្យ SHA-256 មុនដំឡើង។

## ⚠️ ចំណាំ
- **winget**: Windows 10/11 ដែល update ហើយមានស្រាប់។ បើ log បង្ហាញ "winget not found" → update "App Installer" ពី Microsoft Store។
- Telegram ដំឡើងតាម internet ដូច្នេះម៉ាស៊ីនអតិថិជនត្រូវមាន internet។
- **សុវត្ថិភាព**: dashboard មិនទាន់មាន login ទេ (MVP សម្រាប់តែ LAN)។ កុំបើក port 8000 ទៅ internet។ Server អាចបញ្ជាបានតែ task ដែលមានក្នុង `ALLOWED_TASKS` ហើយ agent ធ្វើបានតែ task នៅក្នុង `TASKS` ប៉ុណ្ណោះ។
- **បន្ថែម task ថ្មី**: បង្កើត service ក្នុង `agent/services/` (subclass `AppService`), បន្ថែមក្នុង `TASKS` (`agent/tasks.py`) និងឈ្មោះក្នុង `ALLOWED_TASKS` (`server/main.py`)។

## Agent folder
```
agent/
  agent.py          entry point + main loop
  tasks.py          task allowlist (task name -> function)
  core/             config, logger, system (shell), machine info, server API
  services/         base.py (AppService) + one file per app (telegram.py)
```
