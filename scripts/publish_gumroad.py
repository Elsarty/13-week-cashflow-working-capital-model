"""
scripts/publish_gumroad.py
Phase 2: Headless Gumroad Publish (API v2)

Mandatory Rules Enforced:
1. ALL Gumroad API v2 payloads sent as application/x-www-form-urlencoded via
   urllib.parse.urlencode(..., doseq=True) — NEVER JSON.
2. Exact execution order:
   a. POST /v2/products (draft=true, name, price in cents, description)
   b. POST /v2/files/presign -> S3 PUT raw bytes (capture ETag) -> POST /v2/files/complete
   c. Upload cover_1280x720.png + gallery_01..05.png (2.5s delay between writes)
   d. PUT /v2/products/{id} (attach files[][url], tags, summary, custom_permalink)
   e. PUT /v2/products/{id}/enable?access_token={TOKEN} (token in URL query param)
3. Verification Gate 2: GET /v2/products/{id} -> verify published == true + HTTP 200 on live URL.
4. If /enable returns "You must connect at least one payment method", stop cleanly,
   save draft URL, and flag payout setup required (no retry loop).
5. NEVER print, log, or persist GUMROAD_ACCESS_TOKEN anywhere.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
RELEASE_DIR = ROOT / "release"
LISTING_COPY_PATH = RELEASE_DIR / "listing_copy.json"
LIVE_URLS_PATH = RELEASE_DIR / "live_urls.json"
ZIP_PATH = RELEASE_DIR / "13_Week_Cash_Flow_Model_Pack.zip"

API_BASE = "https://api.gumroad.com/v2"
WRITE_DELAY_SEC = 2.5


def load_gumroad_token() -> str:
    if not ENV_PATH.exists():
        raise FileNotFoundError(".env file not found in workspace root")
    raw_lines = ENV_PATH.read_text(encoding="utf-8-sig").splitlines()
    for line in raw_lines:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "=" in s:
            k, v = s.split("=", 1)
            if k.strip() == "GUMROAD_ACCESS_TOKEN":
                tok = v.strip().strip('"').strip("'")
                if tok:
                    return tok
        else:
            # Support single bare token line cleanly without printing it
            if len(s) >= 20 and " " not in s:
                return s
    raise ValueError("GUMROAD_ACCESS_TOKEN not found in .env")


def redact(text: str, token: str) -> str:
    if not token:
        return text
    return text.replace(token, "[REDACTED]")


def form_request(
    method: str,
    endpoint: str,
    token: str,
    params: list[tuple[str, Any]] | dict[str, Any] | None = None,
    query_token: bool = False,
    timeout: int = 60,
) -> tuple[int, dict[str, Any]]:
    url = f"{API_BASE}{endpoint}"
    if query_token:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}access_token={urllib.parse.quote(token, safe='')}"

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    }

    if isinstance(params, dict):
        items: list[tuple[str, Any]] = list(params.items())
    elif isinstance(params, list):
        items = list(params)
    else:
        items = []

    if not query_token and not any(k == "access_token" for k, _ in items):
        items.insert(0, ("access_token", token))

    if method.upper() == "GET":
        qs = urllib.parse.urlencode(items, doseq=True)
        full_url = f"{url}{'&' if '?' in url else '?'}{qs}" if qs else url
        resp = requests.get(full_url, headers={"Accept": "application/json"}, timeout=timeout)
    else:
        body = urllib.parse.urlencode(items, doseq=True) if items else ""
        resp = requests.request(method.upper(), url, data=body, headers=headers, timeout=timeout)

    try:
        data = resp.json()
    except Exception:
        data = {"success": False, "raw_text": redact(resp.text[:500], token)}
    return resp.status_code, data


def presign_upload_complete(file_path: Path, token: str) -> dict[str, Any]:
    """Upload a local file via Gumroad API v2 presign -> S3 PUT -> complete."""
    file_bytes = file_path.read_bytes()
    file_size = len(file_bytes)

    # Step 1: Presign
    status, presign_resp = form_request(
        "POST",
        "/files/presign",
        token,
        params=[
            ("filename", file_path.name),
            ("file_size", str(file_size)),
        ],
    )
    if status >= 400 or not presign_resp.get("success", True):
        raise RuntimeError(f"Presign failed ({status}): {redact(json.dumps(presign_resp), token)}")

    upload_id = presign_resp.get("upload_id")
    key = presign_resp.get("key")
    parts = presign_resp.get("parts") or []
    part_size = presign_resp.get("part_size")

    if not upload_id or not key or not parts:
        raise RuntimeError(f"Unexpected presign payload keys: {list(presign_resp.keys())} -> {redact(json.dumps(presign_resp)[:400], token)}")

    # Step 2: PUT raw bytes to each presigned S3 URL
    completed_parts: list[tuple[int, str]] = []
    num_parts = len(parts)
    if not part_size:
        # Compute chunk size when single or multi-part
        part_size = file_size if num_parts == 1 else (file_size + num_parts - 1) // num_parts

    for idx, part in enumerate(parts):
        p_num = int(part.get("part_number", idx + 1))
        p_url = part.get("presigned_url") or part.get("url")
        if not p_url:
            raise RuntimeError(f"Missing presigned URL for part {p_num}")
        start = (p_num - 1) * part_size
        end = min(file_size, start + part_size) if num_parts > 1 else file_size
        chunk = file_bytes[start:end]

        s3_resp = requests.put(p_url, data=chunk, timeout=120)
        if s3_resp.status_code not in (200, 201, 204):
            raise RuntimeError(f"S3 PUT failed for part {p_num}: HTTP {s3_resp.status_code} {s3_resp.text[:200]}")
        etag = s3_resp.headers.get("ETag") or s3_resp.headers.get("etag")
        if not etag:
            raise RuntimeError(f"S3 PUT missing ETag header for part {p_num}")
        completed_parts.append((p_num, etag))

    time.sleep(WRITE_DELAY_SEC)

    # Step 3: Complete multipart upload (single-use upload_id)
    complete_params: list[tuple[str, Any]] = [
        ("upload_id", str(upload_id)),
        ("key", str(key)),
    ]
    for p_num, etag in completed_parts:
        complete_params.append(("parts[][part_number]", str(p_num)))
        complete_params.append(("parts[][etag]", etag))

    c_status, c_resp = form_request("POST", "/files/complete", token, params=complete_params)
    if c_status >= 400 or not c_resp.get("success", True):
        raise RuntimeError(f"Files complete failed ({c_status}): {redact(json.dumps(c_resp), token)}")

    return c_resp


def direct_upload_image(img_path: Path, token: str) -> str:
    """Upload PNG via Gumroad ActiveStorage /v2/direct_uploads and return signed_blob_id."""
    img_bytes = img_path.read_bytes()
    md5_b64 = base64.b64encode(hashlib.md5(img_bytes).digest()).decode("ascii")

    st, resp = form_request(
        "POST",
        "/direct_uploads",
        token,
        params=[
            ("blob[filename]", img_path.name),
            ("blob[byte_size]", str(len(img_bytes))),
            ("blob[checksum]", md5_b64),
            ("blob[content_type]", "image/png"),
        ],
    )
    if st >= 400 or not resp.get("signed_id"):
        raise RuntimeError(f"direct_uploads failed ({st}): {redact(json.dumps(resp), token)}")

    signed_id = resp["signed_id"]
    du = resp.get("direct_upload") or {}
    put_url = du.get("url")
    put_headers = du.get("headers") or {"Content-Type": "image/png", "Content-MD5": md5_b64}
    if not put_url:
        raise RuntimeError("Missing direct_upload.url in /direct_uploads response")

    s3_resp = requests.put(put_url, data=img_bytes, headers=put_headers, timeout=120)
    if s3_resp.status_code not in (200, 201, 204):
        raise RuntimeError(f"Direct upload S3 PUT failed: HTTP {s3_resp.status_code} {s3_resp.text[:200]}")

    return signed_id


def upload_cover_image(product_id: str, img_path: Path, token: str) -> tuple[bool, dict[str, Any]]:
    """Upload cover/gallery PNG via /v2/direct_uploads -> POST /v2/products/{id}/covers (signed_blob_id)."""
    try:
        signed_id = direct_upload_image(img_path, token)
        time.sleep(WRITE_DELAY_SEC)
        st, resp = form_request(
            "POST",
            f"/products/{product_id}/covers",
            token,
            params=[("signed_blob_id", signed_id)],
        )
        if st < 400 and resp.get("success"):
            return True, resp
        return False, {"status": st, "resp": resp}
    except Exception as exc:
        return False, {"error": redact(str(exc), token)}


def upload_thumbnail_image(product_id: str, img_path: Path, token: str) -> tuple[bool, dict[str, Any]]:
    """Upload product thumbnail via /v2/direct_uploads -> PUT /v2/products/{id}/thumbnail."""
    try:
        signed_id = direct_upload_image(img_path, token)
        time.sleep(WRITE_DELAY_SEC)
        st, resp = form_request(
            "PUT",
            f"/products/{product_id}/thumbnail",
            token,
            params=[("signed_blob_id", signed_id)],
        )
        if st < 400 and resp.get("success"):
            return True, resp
        return False, {"status": st, "resp": resp}
    except Exception as exc:
        return False, {"error": redact(str(exc), token)}


def save_live_urls(gumroad_record: dict[str, Any]):
    existing = {}
    if LIVE_URLS_PATH.exists():
        try:
            existing = json.loads(LIVE_URLS_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    existing["gumroad"] = gumroad_record
    LIVE_URLS_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def main():
    token = load_gumroad_token()
    listing = json.loads(LISTING_COPY_PATH.read_text(encoding="utf-8"))

    # Quick auth check + check existing products for idempotency
    print("[0/6] Checking Gumroad API v2 credentials & existing products...")
    st_list, list_resp = form_request("GET", "/products", token)
    if st_list == 401 or not list_resp.get("success"):
        print(f"[FAIL] Gumroad authentication failed (HTTP {st_list}): {redact(json.dumps(list_resp), token)}")
        sys.exit(1)

    existing_products = list_resp.get("products") or []
    print(f"[OK] Authenticated cleanly. Existing products on account: {len(existing_products)}")

    product_id = None
    for p in existing_products:
        if p.get("name") == listing["product_title"] or p.get("custom_permalink") == listing["custom_permalink"]:
            product_id = p.get("id")
            print(f"[INFO] Reusing existing matching product_id={product_id} (published={p.get('published')})")
            break

    # Step 1: POST /v2/products (draft=true)
    if not product_id:
        print("[1/6] Creating draft product via POST /v2/products (x-www-form-urlencoded)...")
        create_params = [
            ("name", listing["product_title"]),
            ("price", str(listing["price_cents"])),
            ("currency", "usd"),
            ("description", listing["gumroad_description"]),
            ("draft", "true"),
            ("custom_permalink", listing["custom_permalink"]),
        ]
        st_create, create_resp = form_request("POST", "/products", token, params=create_params)
        if st_create >= 400 or not create_resp.get("success"):
            print(f"[FAIL] POST /v2/products failed ({st_create}): {redact(json.dumps(create_resp), token)}")
            sys.exit(1)
        product = create_resp.get("product") or {}
        product_id = product.get("id")
        print(f"[OK] Draft product created: product_id={product_id}, short_url={product.get('short_url')}")
        time.sleep(WRITE_DELAY_SEC)
    else:
        print("[1/6] Skipped creation (reusing existing product).")

    # Inspect existing product state for idempotency
    existing_prod = {}
    if product_id:
        _, g0 = form_request("GET", f"/products/{product_id}", token)
        existing_prod = g0.get("product") or {}

    # Step 2-4: Upload ZIP deliverable via presign -> S3 PUT -> complete (skip if exact ZIP already attached)
    existing_files = existing_prod.get("files") or []
    has_exact_zip = any(
        f.get("name") == ZIP_PATH.name and int(f.get("size") or 0) == ZIP_PATH.stat().st_size
        for f in existing_files
    )
    zip_file_url = None
    if has_exact_zip:
        print(f"[2/6] Deliverable ZIP already attached ({ZIP_PATH.name}, {ZIP_PATH.stat().st_size:,} bytes) — skipping re-upload.")
    else:
        print(f"[2/6] Uploading deliverable ZIP via /v2/files/presign -> S3 PUT -> /v2/files/complete ({ZIP_PATH.name}, {ZIP_PATH.stat().st_size:,} bytes)...")
        zip_comp = presign_upload_complete(ZIP_PATH, token)
        zip_file_url = zip_comp.get("file_url") or zip_comp.get("url")
        if not zip_file_url:
            print(f"[FAIL] Missing file_url from /v2/files/complete: {redact(json.dumps(zip_comp), token)}")
            sys.exit(1)
        print(f"[OK] Deliverable uploaded cleanly. Canonical file_url captured ({len(zip_file_url)} chars).")
        time.sleep(WRITE_DELAY_SEC)

    # Step 5: Upload cover_1280x720.png and gallery_01..05.png
    existing_covers = existing_prod.get("covers") or []
    media_files = [
        RELEASE_DIR / "cover_1280x720.png",
        RELEASE_DIR / "gallery_01.png",
        RELEASE_DIR / "gallery_02.png",
        RELEASE_DIR / "gallery_03.png",
        RELEASE_DIR / "gallery_04.png",
        RELEASE_DIR / "gallery_05.png",
    ]
    uploaded_covers = len(existing_covers)
    cover_errors = []
    if len(existing_covers) >= len(media_files):
        print(f"[3/6] Product already has {len(existing_covers)} covers attached — skipping cover upload.")
    else:
        print("[3/6] Uploading cover_1280x720.png + gallery_01..05.png via /v2/direct_uploads (2.5s delay)...")
        for img_path in media_files:
            ok, c_res = upload_cover_image(product_id, img_path, token)
            if ok:
                uploaded_covers += 1
                print(f"  [OK] Attached cover/media: {img_path.name}")
            else:
                cover_errors.append({"file": img_path.name, "detail": c_res})
                print(f"  [WARN] Cover attach issue for {img_path.name}: {redact(json.dumps(c_res)[:300], token)}")
            time.sleep(WRITE_DELAY_SEC)

    # Also attach product thumbnail if not yet set
    if not existing_prod.get("thumbnail_url"):
        print("  [3b] Uploading product thumbnail (cover_1280x720.png)...")
        ok_th, th_res = upload_thumbnail_image(product_id, RELEASE_DIR / "cover_1280x720.png", token)
        if ok_th:
            print("  [OK] Product thumbnail attached.")
        else:
            print(f"  [WARN] Thumbnail upload note: {redact(json.dumps(th_res)[:250], token)}")
        time.sleep(WRITE_DELAY_SEC)

    # Step 6: PUT /v2/products/{id} attaching files[][url] (when newly uploaded), tags, custom_summary, custom_permalink
    print("[4/6] Updating product metadata via PUT /v2/products/{id}...")
    update_params: list[tuple[str, Any]] = [
        ("name", listing["product_title"]),
        ("price", str(listing["price_cents"])),
        ("description", listing["gumroad_description"]),
        ("custom_summary", listing["summary"]),
        ("summary", listing["summary"]),
        ("custom_permalink", listing["custom_permalink"]),
    ]
    if zip_file_url:
        update_params.append(("files[][url]", zip_file_url))
        update_params.append(("files[][name]", ZIP_PATH.name))
    for tag in listing["tags"][:5]:
        update_params.append(("tags[]", tag))

    st_upd, upd_resp = form_request("PUT", f"/products/{product_id}", token, params=update_params)
    if st_upd >= 400 or not upd_resp.get("success"):
        print(f"[WARN] PUT /v2/products/{product_id} with files[][name] returned ({st_upd}): {redact(json.dumps(upd_resp)[:400], token)}")
        # Retry once without files[][name] in case Gumroad only expects files[][url]
        time.sleep(WRITE_DELAY_SEC)
        update_params_min: list[tuple[str, Any]] = [
            ("name", listing["product_title"]),
            ("price", str(listing["price_cents"])),
            ("description", listing["gumroad_description"]),
            ("summary", listing["summary"]),
            ("custom_permalink", listing["custom_permalink"]),
            ("files[][url]", zip_file_url),
        ]
        for tag in listing["tags"][:5]:
            update_params_min.append(("tags[]", tag))
        st_upd, upd_resp = form_request("PUT", f"/products/{product_id}", token, params=update_params_min)
        if st_upd >= 400 or not upd_resp.get("success"):
            print(f"[FAIL] PUT /v2/products/{product_id} failed ({st_upd}): {redact(json.dumps(upd_resp), token)}")
            sys.exit(1)

    upd_prod = upd_resp.get("product") or {}
    print(f"[OK] Product updated. short_url={upd_prod.get('short_url')}, file_info={upd_prod.get('file_info')}")
    time.sleep(WRITE_DELAY_SEC)

    # Step 7: PUT /v2/products/{id}/enable?access_token={TOKEN} (MANDATORY query param)
    print("[5/6] Publishing product via PUT /v2/products/{id}/enable?access_token=... ...")
    st_en, en_resp = form_request("PUT", f"/products/{product_id}/enable", token, params=[], query_token=True)
    en_msg = str(en_resp.get("message") or en_resp.get("error") or "")

    if st_en >= 400 or not en_resp.get("success"):
        if "payment method" in en_msg.lower() or "payout" in en_msg.lower():
            print(f"[BLOCKED: PAYOUT REQUIRED] Gumroad /enable returned: {en_msg}")
            # Fetch draft product info cleanly
            _, g_resp = form_request("GET", f"/products/{product_id}", token)
            p_info = g_resp.get("product") or upd_prod
            record = {
                "status": "draft_payout_required",
                "product_id": product_id,
                "published": bool(p_info.get("published", False)),
                "short_url": p_info.get("short_url"),
                "edit_url": f"https://app.gumroad.com/products/{product_id}/edit",
                "price_usd": listing["price_usd"],
                "covers_uploaded": uploaded_covers,
                "blocker": en_msg,
            }
            save_live_urls(record)
            print("[SAVED] Draft metadata saved to release/live_urls.json (payout setup required).")
            sys.exit(2)
        else:
            print(f"[FAIL] /enable returned ({st_en}): {redact(json.dumps(en_resp), token)}")
            sys.exit(1)

    print("[OK] /enable succeeded!")
    time.sleep(2.0)

    # Step 8: Verification Gate 2 — GET /v2/products/{id} + HTTP 200 on live public URL
    print("[6/6] Running Verification Gate 2 (GET /v2/products/{id} + HTTP 200 check)...")
    st_get, get_resp = form_request("GET", f"/products/{product_id}", token)
    if st_get >= 400 or not get_resp.get("success"):
        print(f"[FAIL] GET /v2/products/{product_id} failed ({st_get}): {redact(json.dumps(get_resp), token)}")
        sys.exit(1)

    prod_final = get_resp.get("product") or {}
    is_published = bool(prod_final.get("published"))
    public_url = prod_final.get("short_url") or prod_final.get("url")
    if not is_published:
        print(f"[FAIL] Verification Gate 2 failed: published={is_published}")
        sys.exit(1)

    http_status = None
    if public_url:
        pub_resp = requests.get(public_url, allow_redirects=True, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        http_status = pub_resp.status_code

    record = {
        "status": "published" if (is_published and http_status == 200) else "published_check_warn",
        "product_id": product_id,
        "published": is_published,
        "short_url": public_url,
        "custom_permalink": prod_final.get("custom_permalink"),
        "price_usd": listing["price_usd"],
        "public_http_status": http_status,
        "files_attached": [f.get("name") for f in (prod_final.get("files") or [])],
        "covers_count": len(prod_final.get("covers") or []),
        "thumbnail_url": prod_final.get("thumbnail_url"),
        "custom_summary": prod_final.get("custom_summary"),
        "cover_errors_count": len(cover_errors),
    }
    save_live_urls(record)
    print(f"[PASS] Verification Gate 2: published={is_published}, public_url={public_url}, HTTP={http_status}, covers={record['covers_count']}/6, files={record['files_attached']}, thumbnail={'YES' if record['thumbnail_url'] else 'NO'}")
    if http_status != 200:
        print(f"[WARN] Public URL returned HTTP {http_status}")
        sys.exit(1)


if __name__ == "__main__":
    main()
