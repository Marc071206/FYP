FYP UI UPDATE - COPY/OVERLAY PACKAGE

HOW TO APPLY
1. Make a backup copy of your current FYP folder.
2. Extract this ZIP.
3. Open the extracted FYP_UI_Overlay folder.
4. Copy the FYP, accounts, pcbuilder, core and static folders into your existing project folder (the folder containing manage.py).
5. If Windows asks whether to replace files, choose Replace the files in the destination.
6. Do NOT delete or replace .env, .venv, .git, your database, or other files not included in this ZIP.

WHAT THIS PACKAGE CHANGES
- Adds a shared stylesheet at static/css/style.css.
- Adds a shared navigation bar and loads the stylesheet in the existing 10 account and PC Builder templates.
- Adds a simple homepage at core/templates/core/home.html.
- Adds the homepage route at / and includes the existing products URL configuration at /products/.
- Keeps the existing account and PC Builder view/model logic unchanged, except core/views.py which now renders the homepage.

IMPORTANT
This package was prepared from the ZIP uploaded in this conversation. It has not been run against your local MySQL database or browser. After copying, run: python manage.py check
Then start the server: python manage.py runserver
Open: http://127.0.0.1:8000/
