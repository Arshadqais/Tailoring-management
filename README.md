# Jalal Tailors

A browser-based website for a tailor shop, with a layout for laptop and desktop screens. It opens in Urdu, with an English switch.

## Run on your Windows laptop

Open the project folder in VS Code and run this in its PowerShell terminal with Python 3.10 or newer installed:

```powershell
py server.py
```

Open `http://127.0.0.1:3000` in Chrome or Edge and keep the terminal running. Choose **Create an account** to set your own username and password. Sign in with those credentials on later visits. Each account starts with an empty customer list and its own serial numbers. The former shared login and its customer records are unavailable in the website. Existing SQLite rows are retained during the upgrade so the host can still make a backup.

## Find, edit, and print measurements

1. Under **گاہک**, use the separate name and number search boxes. The number box accepts a mobile number or a customer serial such as **001**. The same customer keeps that number for repeat visits.
2. Choose **ناپ بدلیں** to edit saved measurements, or **ناپ پرنٹ کریں** to print them as saved. **محفوظ کریں اور پرنٹ کریں** prints after saving changes.
3. Choose **نیا آرڈر** on the customer’s record to start a repeat order with the saved measurements filled in. Review or change them, then save. The order keeps its own copy for reprinting later.

## Deploy on Render with a persistent disk

In Render, create a **Blueprint** from this GitHub repository and review the plan and charges before deploying. The Blueprint uses a paid Starter web service with one 1 GB persistent disk. Render supplies HTTPS and the listening port. SQLite stores the live database at `/var/data/tailor.sqlite3`, which remains on the disk across restarts and redeploys.

This deployment starts with an empty database when the attached disk is new. Open the Render URL and use **Create an account**. After your first login, create a test customer and confirm the record is available after a service restart. If moving an existing database later, use a consistent SQLite backup. Keep the Vercel project in place until the new deployment is verified.

To make a backup from a Render shell, run `python server.py --backup` and download a copy to secure storage outside the Render disk. Configure Twilio in the Render service's **Environment** settings if you want automatic SMS.

## Use on a phone

Host the app on a private HTTPS deployment with a persistent volume. Configure the host to run `python3 server.py`, set `TAILOR_HOST=0.0.0.0`, and set `TAILOR_DB` to a database path on the persistent volume. Terminate HTTPS at the hosting proxy. The server is intended to run behind that proxy as a single application process with persistent local storage. `TAILOR_PASSWORD` is no longer used. Restarting signs out active sessions. Back up the database before upgrading an existing deployment.

Open the HTTPS address on the phone and choose **Add to Home Screen** or **Install app** in the browser menu. Internet access to the server is required for saving and retrieving measurements.

1. Tap **نیا ناپ**, enter the customer's name, mobile number, and the measurements you need, then tap **ناپ محفوظ کریں**. The form creates a stitching order by default.
2. Under **گاہک**, search by name or number, open saved measurements, or create another order.
3. Under **آرڈر**, tap **تیار ہوگیا**. In phone SMS mode, tap **پیغام کھولیں**, then tap **Send** in the phone's SMS app.

## Print an order slip

With **سلائی کا آرڈر بنائیں** selected, enter the number of suits, plus the pickup date and price when available. The quantity appears on both copies of the slip. Orders saved before quantity was introduced show a dash. Saving opens a slip with the customer receipt above the cut line and the shop’s measurements below it. Choose **پرچی پرنٹ کریں** to print it or save a PDF from your browser. Reopen it later with **پرچی** on the order.

New slips keep the customer details and measurements from the time the order was entered. Older orders use the current customer details and show a dash for prices that were never stored. Old measurement fields outside the new form remain in SQLite. Previous receipts with a recorded advance keep their original payment figures.

## Automatic SMS

1. Create the intended shop account through signup. On the host, run `python3 server.py --list-accounts` using the deployed database to find that account's ID.
2. Set `TAILOR_SMS_ACCOUNT_IDS` to the approved IDs, separated by commas. Configure `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM` in the host’s secret settings. `TWILIO_FROM` can be a supported SMS sender or a Twilio Messaging Service SID. The server needs HTTPS access to `api.twilio.com`.
3. In Twilio, verify messaging permissions for Pakistan, an eligible sender, and any trial-recipient verification requirements. Pakistan numbers are stored as `+92…`. Restart the deployment and mark a test order ready for a number you control. Check the Twilio messaging logs for delivery or a carrier error. An accepted request is shown as queued. The website does not track final carrier delivery.

A public signup cannot use the deployment’s Twilio credentials unless the account ID is approved. Accounts without automatic SMS can open SMS on a phone or copy the prepared message from a laptop. If Twilio reports a definite rejection, the same manual option is available. If the status is uncertain, check the provider logs before sending again.

## Keep records long term

SQLite stores records in `data/tailor.sqlite3` on the laptop. The site enables write-ahead journaling, full synchronization, and foreign key checks. Keep the live database on the laptop’s local disk and make regular backups. A drive failure can destroy both the live file and backups on the same drive.

In another VS Code terminal, create a dated, verified backup even while the website runs:

```powershell
py server.py --backup
```

Copy the resulting file from `data/backups` to a secure location on a separate drive. On a new PC, with the website stopped, place a copy of the chosen backup at `data/tailor.sqlite3`. It includes customer details, orders, and the account password hashes.

The uploaded website's files define the old form. Any records previously saved in a browser stay in that browser's local storage and are not included in the uploaded source files.
