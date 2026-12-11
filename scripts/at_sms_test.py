"""Jaribio la SMS API ya Africa's Talking — toka kwenye terminal.

Inatumia endpoint ile ile ya ``bulk (legacy)``:
  sandbox: https://api.sandbox.africastalking.com/version1/messaging
  live:    https://api.africastalking.com/version1/messaging

Mfano (sandbox):
    AT_USERNAME=sandbox AT_API_KEY=xxxx AT_PHONE=+254711XXXYYY \
        python -m scripts.at_sms_test

Mfano (live, Tanzania):
    AT_USERNAME=myapp AT_API_KEY=xxxx AT_SENDER_ID=KUBADILI \
        AT_PHONE=+255763795801 python -m scripts.at_sms_test --env live

Chaguzi:
    --dry-run   onyesha request tu, usitume SMS
    --fetch     baada ya kutuma, ita ``GET /version1/messaging`` (fetch messages)
    --raw       onyesha JSON yote ya jibu
"""
import argparse
import json
import os
import sys

import httpx

SANDBOX_URL = "https://api.sandbox.africastalking.com/version1/messaging"
LIVE_URL = "https://api.africastalking.com/version1/messaging"
TIMEOUT = 20.0

# Kutoka https://developers.africastalking.com/docs/sms/sending/bulk
STATUS_CODES = {
    100: "Processed",
    101: "Sent",
    102: "Queued",
    401: "RiskHold",
    402: "InvalidSenderId",
    403: "InvalidPhoneNumber",
    404: "UnsupportedNumberType",
    405: "InsufficientBalance",
    406: "UserInBlacklist",
    407: "CouldNotRoute",
    409: "DoNotDisturbRejection",
    500: "InternalServerError",
    501: "GatewayError",
    502: "RejectedByGateway",
}


def explain(code) -> str:
    try:
        return f"{code} {STATUS_CODES.get(int(code), 'Unknown')}"
    except (TypeError, ValueError):
        return f"{code} Unknown"


def build_payload(username: str, phone: str, message: str, sender: str) -> dict:
    data = {"username": username, "to": phone, "message": message}
    if sender:
        data["from"] = sender
    return data


def send(url: str, api_key: str, data: dict, raw: bool) -> int:
    headers = {
        "apiKey": api_key,
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    print(f"POST {url}")
    print(f"body: {data}")
    resp = httpx.post(url, data=data, headers=headers, timeout=TIMEOUT)
    print(f"HTTP {resp.status_code}")

    try:
        body = resp.json()
    except Exception:
        print(f"body (si JSON): {resp.text[:500]}")
        if resp.status_code in (401, 403):
            print("Kidokezo: apiKey si sahihi au haipo. Sandbox inatumia "
                  "username=sandbox; live inatumia username ya app yako.")
        return 1

    if raw:
        print(json.dumps(body, indent=2, ensure_ascii=False))

    block = body.get("SMSMessageData") or {}
    print(f"Message: {block.get('Message', '(hakuna)')}")
    recipients = block.get("Recipients") or []
    if not recipients:
        print("Recipients: (tupu) — angalia --raw kwa maelezo ya kosa")
        return 1
    for r in recipients:
        print(
            f"  → {r.get('number')} | statusCode {explain(r.get('statusCode'))}"
            f" | status {r.get('status')} | cost {r.get('cost')}"
            f" | messageId {r.get('messageId')}"
        )
    ok = any(str(r.get("statusCode")) in ("100", "101", "102") for r in recipients)
    return 0 if ok else 1


def fetch_messages(url: str, username: str, api_key: str) -> int:
    headers = {"apiKey": api_key, "Accept": "application/json"}
    print(f"\nGET {url} (fetch messages)")
    resp = httpx.get(
        url, params={"username": username}, headers=headers, timeout=TIMEOUT
    )
    print(f"HTTP {resp.status_code}")
    print(json.dumps(resp.json(), indent=2, ensure_ascii=False)[:2000])
    return 0 if resp.status_code in (200, 201) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Test Africa's Talking SMS API")
    parser.add_argument("--env", choices=["sandbox", "live"], default="sandbox")
    parser.add_argument("--phone", default=os.getenv("AT_PHONE", ""))
    parser.add_argument("--message", default="Kubadilishana Vituo: jaribio la SMS.")
    parser.add_argument("--username", default=os.getenv("AT_USERNAME", ""))
    parser.add_argument("--api-key", default=os.getenv("AT_API_KEY", ""))
    parser.add_argument("--sender", default=os.getenv("AT_SENDER_ID", ""))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    url = SANDBOX_URL if args.env == "sandbox" else LIVE_URL
    username = args.username.strip() or ("sandbox" if args.env == "sandbox" else "")
    api_key = args.api_key.strip()

    if not args.phone:
        print("Kosa: weka --phone au AT_PHONE (format +255.. au +254..)", file=sys.stderr)
        return 2
    if not args.phone.startswith("+"):
        print("Kosa: namba lazima ianze na '+' (E.164), k.m. +255763795801", file=sys.stderr)
        return 2
    if not username:
        print("Kosa: weka --username au AT_USERNAME", file=sys.stderr)
        return 2
    if not api_key and not args.dry_run:
        print("Kosa: weka --api-key au AT_API_KEY", file=sys.stderr)
        return 2

    data = build_payload(username, args.phone, args.message[:160], args.sender.strip())
    print(f"env: {args.env} | username: {username} | sender: {args.sender or '(default AFRICASTKNG)'}")
    print(f"apiKey: {'*' * 8}{api_key[-4:] if len(api_key) > 4 else ''}")
    if len(args.sender.strip()) > 11:
        print(
            f"Tahadhari: sender '{args.sender.strip()}' ina herufi "
            f"{len(args.sender.strip())}, zaidi ya kikomo cha 11 cha sender ID."
            " Angalia dashboard jina halisi lililoidhinishwa."
        )

    if args.dry_run:
        print(f"POST {url}")
        print(f"body: {data}")
        print("dry-run: hakuna SMS iliyotumwa")
        return 0

    code = send(url, api_key, data, args.raw)
    if args.fetch:
        fetch_code = fetch_messages(url, username, api_key)
        code = max(code, fetch_code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
