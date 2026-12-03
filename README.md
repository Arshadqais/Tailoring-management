# Jalal Tailors

A browser-based website for a tailor shop, with a layout for laptop and desktop screens. It opens in Urdu, with an English switch.

## Run on your Windows laptop

Open the project folder in VS Code and run this in its PowerShell terminal with Python 3.10 or newer installed:

```powershell
py server.py
```

Open `http://127.0.0.1:3000` in Chrome or Edge and keep the terminal running. Log in as `jalal` with the shop password. On a new database, choose and confirm a password in the terminal on first launch. Existing databases keep their saved password.

## Find, edit, and print measurements

1. Under **گاہک**, use the separate name and number search boxes. The number box accepts a mobile number or a customer serial such as **001**. The same customer keeps that number for repeat visits.
2. Choose **ناپ بدلیں** to edit saved measurements, or **ناپ پرنٹ کریں** to print them as saved. **محفوظ کریں اور پرنٹ کریں** prints after saving changes.
3. Choose **نیا آرڈر** on the customer’s record to start a repeat order with the saved measurements filled in. Review or change them, then save. The order keeps its own copy for reprinting later.

## Use on a phone

Host the app on a private HTTPS deployment with a persistent volume. Configure the host to run `python3 server.py`, set `TAILOR_HOST=0.0.0.0` and a strong `TAILOR_PASSWORD` in its secret settings, and set `TAILOR_DB` to a database path on the persistent volume. Terminate HTTPS at the hosting proxy. The development server is meant to sit behind that proxy. Restrict access to the shop's users. To reset the password, stop the server, start it once with a new `TAILOR_PASSWORD` value (8–256 characters), then remove the variable for subsequent starts. Restarting signs out active sessions.

Open the HTTPS address on the phone and choose **Add to Home Screen** or **Install app** in the browser menu. Internet access to the server is required for saving and retrieving measurements.

1. Tap **نیا ناپ**, enter the customer's name, mobile number, and the measurements you need, then tap **ناپ محفوظ کریں**. The form creates a stitching order by default.
2. Under **گاہک**, search by name or number, open saved measurements, or create another order.
3. Under **آرڈر**, tap **تیار ہوگیا**. In phone SMS mode, tap **پیغام کھولیں**, then tap **Send** in the phone's SMS app.

## Print an order slip

With **سلائی کا آرڈر بنائیں** selected, enter the number of suits, plus the pickup date and price when available. The quantity appears on both copies of the slip. Orders saved before quantity was introduced show a dash. Saving opens a slip with the customer receipt above the cut line and the shop’s measurements below it. Choose **پرچی پرنٹ کریں** to print it or save a PDF from your browser. Reopen it later with **پرچی** on the order.

New slips keep the customer details and measurements from the time the order was entered. Older orders use the current customer details and show a dash for prices that were never stored. Old measurement fields outside the new form remain in SQLite. Previous receipts with a recorded advance keep their original payment figures.

## Automatic SMS

Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM` in the deployment's secret settings. `TWILIO_FROM` can be an SMS-capable sender or a Twilio Messaging Service SID. The server needs HTTPS access to `api.twilio.com`. Verify which sender and account permissions support delivery to your customers' country before going live.

Once configured, marking an order ready submits its SMS to Twilio. The app shows whether Twilio accepted it for delivery. Check actual delivery in Twilio's messaging logs. If the response is uncertain, check those logs before sending again.

## Keep records long term

SQLite stores records in `data/tailor.sqlite3` on the laptop. The site enables write-ahead journaling, full synchronization, and foreign key checks. Keep the live database on the laptop’s local disk and make regular backups. A drive failure can destroy both the live file and backups on the same drive.

In another VS Code terminal, create a dated, verified backup even while the website runs:

```powershell
py server.py --backup
```

Copy the resulting file from `data/backups` to a secure location on a separate drive. On a new PC, with the website stopped, place a copy of the chosen backup at `data/tailor.sqlite3`. It includes customer details, orders, and the saved password hash.

The uploaded website's files define the old form. Any records previously saved in a browser stay in that browser's local storage and are not included in the uploaded source files.
