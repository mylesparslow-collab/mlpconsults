# Postcard pilot: 200 Orange County HVAC contractors

Test whether a finished website preview plus one postcard turns cold contractors into paying clients, with no calls and no email.

## How it works

1. **List:** the state license board's free download of every licensed C-20 (HVAC) contractor in Orange County: name, mailing address, phone, license number, issue date and workers' comp status.
2. **Pick 200:** two cells of 100 each. Cell A is owner-operators (workers' comp exempt, so no employees). Cell B is shops with employees. The test shows which group buys.
3. **Preview site:** one page per contractor at a private link, built only from facts in their license record. Every page says at the top that it's a preview, not their official site. Pages are noindex and live in their own Cloudflare Pages project, never in this public repo.
4. **Postcard:** 6x4 inches. The front shows their own site on a phone. The back has a personal QR code and a short code to type.
5. **Close:** a Stripe Payment Link on the page carries the prospect's code, so every payment traces back to its card and cell.

## Run it (on the Mac)

```bash
cd ~/path/to/mlpconsults && git pull
python3 -m pip install --user qrcode pypdf jinja2 xlrd openpyxl pandas playwright && python3 -m playwright install chromium
python3 pilot/pilot.py select ~/Downloads/<cslb file>.xls   # picks the 200
python3 pilot/pilot.py build                                   # previews, cards, mailing file
npx wrangler pages deploy pilot/out/site --project-name mlp-previews   # puts previews online
```

Test without real data first: `python3 pilot/pilot.py sample --zone` builds four fictional contractors, with the address area outlined in red.

## Before a real run

- `config.json`: Stripe Payment Link, contact phone, return address (marked TODO).
- Point `preview.mlpconsults.com` at the `mlp-previews` Pages project (Cloudflare dashboard, Custom domains).
- Check the card against your mail service's 6x4 template before uploading. The address zone here (bottom right, 2.95 x 2.05 in) is an estimate.

## Reading the result

Fill in `out/tracking.csv` as things happen, or let Stripe and Cloudflare Web Analytics fill it (per-path page views show which codes were scanned). Compare cells A and B on scans, replies and payments.

## Rules this follows

- Only facts from the license record appear as facts. Everything else is labeled as a placeholder.
- No calls or texts. Phone and text outreach needs consent under the TCPA. Mail needs none.
- Anyone who asks to be removed gets their page taken down and goes on `exclude_license_numbers`.
