# Public sample demo on an existing EC2 host

This is a disposable, synthetic deployment, not a switch for the team site. A new browser opens the dashboard without a sign-in step or shared key. A secure, HttpOnly cookie scopes visits. A sample submission or rule save starts a new workspace for that browser. Tabs using the same cookie share progress; other visitors cannot view or reset those runs. Access expires two hours after the first write. Resets and expiry do **not** delete historical records. Use fictional data even in review notes. There is no manager credential or real payment action here.

The demo uses a new Compose project, an isolated Postgres volume and local OCR, BGE and decision model caches. No private DB, people file, notification URL, admin token, paid reader or cloud API key is supplied. The intake accepts the bundled samples only. Custom PDFs, register changes, policy uploads and automation triggers are disabled. Request, queue and lifetime capacity limits are for a short evaluation, not production hosting or a spending cap. The extra stack needs CPU, disk and RAM. The host and public IP can consume AWS credits.

## Run from the clean demo branch, not the private compose directory

Use an Ubuntu EC2 host with Docker Compose v2, both cached model directories, a public IPv4 address and TCP 80/443 available to browsers and certificate validation. Restrict SSH to your own IP. Do not open Postgres or the API to the internet. Leave the existing private stack on loopback. Do not copy its environment into this checkout.

Run `bash public-demo.sh`. It reads the EC2 public IPv4 with IMDSv2 and uses a third-party sslip.io hostname. Alternatively pass a DNS name that already points to the server: `bash public-demo.sh demo.example.org`. Prefer your own DNS if available. Keep the same address for the review. DNS availability and certificate issuance are not guaranteed. The script checks guest access locally before starting Caddy and prints a candidate URL only after a local HTTPS check. Verify the root URL over mobile data and in a clean private window, run a sample, then confirm a second browser starts empty. Never submit the console URL or localhost.

To stop publication run `bash public-demo.sh down` from the same checkout. This leaves demo volumes intact. Remove the public inbound rules when finished. Generated DB passwords stay in the owner's configuration directory, outside the Git working tree. Do not share that file, browser cookies or Compose config output. Stopping this project does not stop EC2 or the separate private project.

## Verification scope

Test the visitor and private-access boundaries with `python -m pytest -q tests/test_visitors.py tests/test_deployment.py tests/test_workspaces.py::test_no_auth_fallback tests/test_workspaces.py::test_invalid_directory`. Run `npm run build` in web. The visitor fixture replaces only the dedicated database address check to allow the disposable test engine. The real deployment rejects staff credentials and any ordinary app database. The Docker/Postgres, external DNS and public TLS checks must still be run on the host.
