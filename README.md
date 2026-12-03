# Jalal Tailors

A small, installable web app for a tailor shop. It opens in Urdu, with an English switch. Save a customer's phone number and Kameez/Shalwar measurements, reuse the latest saved measurements for repeat orders, and mark clothes ready for pickup.

## Run on the development machine

The app uses Python 3.10+ and SQLite from the Python standard library.

```sh
python3 server.py
```

The development server listens at `127.0.0.1:3000` by default. On first launch, choose and confirm a shop password in the terminal. Open the app in your browser and log in with that password. The password hash is saved in SQLite, so later launches reuse the same password.

## Use on a phone

Host the app on a private HTTPS deployment with a persistent volume. Configure the host to run `python3 server.py`, set `TAILOR_HOST=0.0.0.0` and a strong `TAILOR_PASSWORD` in its secret settings, and set `TAILOR_DB` to a database path on the persistent volume. Terminate HTTPS at the hosting proxy. The development server is meant to sit behind that proxy. Restrict access to the shop's users. To reset the password, stop the server, start it once with a new `TAILOR_PASSWORD` value (8–256 characters), then remove the variable for subsequent starts. Restarting signs out active sessions.

Open the HTTPS address on the phone and choose **Add to Home Screen** or **Install app** in the browser menu. Internet access to the server is required for saving and retrieving measurements.

1. Tap **نیا ناپ**, enter the customer's name, mobile number, and the measurements you need, then tap **ناپ محفوظ کریں**. The form creates a stitching order by default.
2. Under **گاہک**, search by name or number, open saved measurements, or create another order.
3. Under **آرڈر**, tap **تیار ہوگیا**. In phone SMS mode, tap **پیغام کھولیں**, then tap **Send** in the phone's SMS app.

## Print an order slip

With **سلائی کا آرڈر بنائیں** selected, enter the pickup date, price, and advance if available. Saving opens a slip with the customer receipt above the cut line and the shop’s measurements below it. Choose **پرچی پرنٹ کریں** to print it or save a PDF from your browser. Reopen it later with **پرچی** on the order.

New slips keep the customer details and measurements from the time the order was entered. Older orders use the current customer details and show a dash for prices that were never stored. Old measurement fields outside the new form remain in SQLite.

## Automatic SMS

Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM` in the deployment's secret settings. `TWILIO_FROM` can be an SMS-capable sender or a Twilio Messaging Service SID. The server needs HTTPS access to `api.twilio.com`. Verify which sender and account permissions support delivery to your customers' country before going live.

Once configured, marking an order ready submits its SMS to Twilio. The app shows whether Twilio accepted it for delivery. Check actual delivery in Twilio's messaging logs. If the response is uncertain, check those logs before sending again.

## Keep records long term

The database defaults to `data/tailor.sqlite3`. Data is stored on the server and is shared across devices using that deployment. Keep the database on persistent storage and back it up regularly to a separate secure location. For a consistent SQLite backup while the server runs:

```sh
python3 - /path/to/live.sqlite3 /path/to/dated-backup.sqlite3 <<'PY'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as live, sqlite3.connect(sys.argv[2]) as backup:
    live.backup(backup)
PY
```

The uploaded website's files define the old form. Any records previously saved in a browser stay in that browser's local storage and are not included in the uploaded source files.
