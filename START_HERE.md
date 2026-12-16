# Start here — Windows

This ZIP contains ONE Django project. After extraction, open the folder containing this file and manage.py. Do not put it inside the old project's inventory folder or inside another smart-inventory folder.

## 1. Extract separately

Assuming the ZIP was saved in Downloads, run these PowerShell commands (no PS prompt text):

```powershell
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\smart-inventory-final.zip" -DestinationPath "$env:USERPROFILE\smart-inventory-final"
Set-Location "$env:USERPROFILE\smart-inventory-final\smart-inventory"

Set-Location "C:\Users\gunda\Downloads\smart-inventory-final"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt   
code .
```

If you already used that destination, choose a fresh destination name. Keep your current working project until this version has been verified.

## 2. Prepare your local environment

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Your earlier project used `C:\Users\gunda\smart-inventory`. If its local .env connects successfully, copy that file into this new project on YOUR computer:

```powershell
Copy-Item "$env:USERPROFILE\smart-inventory\.env" .env
```

If it does not exist, copy .env.example to .env, edit it in VS Code, generate a Django secret using the command in README.md, and enter your local PostgreSQL database name, username and password. Do not paste secrets into chat. Set PUBLIC_BASE_URL=http://127.0.0.1:8000 for local reset links. Use DJANGO_DEBUG=1 locally and 0 on Render.

If you have uploaded photos in the old project, copy its media directory into the new project. The location stored in .env as INVENTORY_MEDIA_ROOT takes precedence; an absolute path may already point to the old directory. Preserve it until you have verified a copied replacement. Back up database and media before applying migrations; docs/OPERATIONS.md explains the commands and separate restore target.

## 3. Check and start

```powershell
.\.venv\Scripts\python.exe manage.py test --settings=config.settings_test
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Open http://127.0.0.1:8000/ . This version has a real home route. Existing user passwords are in your database; copying code or changing DEMO_* variables does not reset them. If needed, stop the server with Ctrl+C and run `manage.py changepassword north_storekeeper` using the virtual-environment Python above. If you have no administrator, run `manage.py createsuperuser` once. Start the server again afterward.

There is no need to activate the virtual environment, so PowerShell's Activate.ps1 execution policy will not block these commands. To use the optional startup script, run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local.ps1`; the setting applies only to that PowerShell process.

## 4. Deployment and remaining acceptance

Use docs/OPERATIONS.md for Render commands and email/worker/media configuration. Windows development uses runserver. Gunicorn and shell `&&` commands belong to Render/Linux.

Read docs/REQUIREMENTS.md for implemented features and outstanding environment/mentor/video checks. The archive includes actual isolated test output and a successful real-HTTP smoke check. The browser and PostgreSQL acceptance runs are supplied as scripts and CI, not claimed as completed runs.
