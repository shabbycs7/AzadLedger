# Windows 11 setup, step by step

Allow about an hour, mostly downloads. You need about 9 GB of free space and 8 GB of memory.

## Do you already have Azad Ledger Agent?

You do not need to install everything again.

1. Close its two black windows.
2. Right-click the new zip, choose **Extract All**, and pick **the same place as before** (for example `C:\Projects`), so the new files go into the old `azad-ledger-agent` folder. Choose **Replace the files** when Windows asks. Your cases, keys and the voice download stay.
3. Double-click **start_windows.bat**. The first time it installs one new package, updates the database, and asks about the download for better Urdu voice and English translation (up to 2.4 GB, once). Press **Y**.

If you unzip into a new folder instead, the new copy cannot open the old cases, because they are locked with the old folder's key. Setup tells you so. Invented demo cases are then replaced by fresh ones. If you typed in cases yourself, it asks you first.

**Did you install the first version, WorkerShield?** Close its windows. This version has its own folder and database, so nothing is overwritten.

## Step 1. Unzip the project

Right-click the zip file, choose **Extract All**, and pick a short path without special characters, such as `C:\Projects`. You should end up with `C:\Projects\azad-ledger-agent`.

## Step 2. Install three programs

| Program | Where | Important |
|---|---|---|
| Python 3.12 | https://www.python.org/downloads/ | On the first screen, tick **Add python.exe to PATH**. If you use Anaconda, install this one as well; they can live side by side. |
| Node.js LTS | https://nodejs.org/ | Keep all the default choices. |
| PostgreSQL 16 | https://www.postgresql.org/download/windows/ | It asks you to choose a password for the user `postgres`. **Write it down.** Keep port 5432. At the end, untick Stack Builder. |

You already have these if you installed the earlier version. Tesseract is no longer needed.

## Step 3. Run the setup

Open the `azad-ledger-agent` folder and double-click **setup_windows.bat**. If Windows shows a blue "protected your PC" box, choose **More info**, then **Run anyway**.

It does everything in five parts and stops for you twice:

1. **It asks for the `postgres` password** from step 2, so it can create the database. Nothing appears while you type. That is normal.
2. **It asks about the download for voice and translation** (2.4 GB). Press **Y**. Press **N** to do it later in the Admin dashboard.

Wait for **Setup finished**.

## Step 4. Start

Double-click **start_windows.bat**. Two black windows open. Leave them open. Your browser opens http://localhost:5173 when everything is ready.

There is no sign-in. The buttons at the bottom of the first page open the NGO, legal and admin dashboards and the page where lawyers apply.

To stop, close both black windows.

Now follow [DEMO_WALKTHROUGH.md](DEMO_WALKTHROUGH.md).

## Add voice to text and translation later

Open the **Admin dashboard**, choose **Settings and voice** and press **Download both**. A bar shows how far it is. You can keep working, and no restart is needed. After that, press **Speak** beside any box and talk. The app notices by itself whether it is Urdu or English.

## If something goes wrong

| What you see | What to do |
|---|---|
| `Python ... was not found` | Install Python 3.12 again and tick **Add python.exe to PATH**. |
| `PostgreSQL is not running on this computer` | Press the Windows key, type `services`, open it, find **postgresql-x64-16**, right-click, **Start**. |
| `That password was not accepted` | It wants the password you chose while installing PostgreSQL, not your Windows password. |
| `address already in use`, or port 5173 or 8000 is busy | Another copy is running. Close all the black windows and start again. |
| `DLL load failed` | Install the Microsoft Visual C++ Redistributable from https://aka.ms/vs/17/release/vc_redist.x64.exe, restart, and run setup again. |
| The page says "Getting ready" for more than two minutes | Look at the backend window. Its last lines say what is wrong. |
| A recording is saved but not written down | The voice download is missing. See "Add voice to text later" above. |
| Writing down a recording is slow | It uses the processor, not a graphics card. A short recording can take from ten seconds to a minute. Close other large programs. |
| It says **Translating…** for a while | A page with a lot of text takes a few seconds for each sentence the first time. After that it is kept. |
| Nothing happens when you press **Mail app on this computer** | Windows has no mail program set up. Use **Open in Gmail** or **Open in Outlook**. |
| `DATA_ENCRYPTION_KEY is not a valid Fernet key` | Delete `backend\.env` and run setup again. Only do this with demo data: old encrypted data becomes unreadable. |
| `npm ci` fails | Check the internet connection. Delete `frontend\node_modules` and run setup again. |

## Do not share these

`backend\.env` holds your secret keys. Never send it to anyone or upload it to GitHub. The project already tells Git to ignore it.
