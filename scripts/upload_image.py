"""
Supabase Storage image upload script for the SIAS social automation pipeline.

Converts a source image to JPEG, validates size, uploads to the correct
Supabase project bucket, and verifies the public URL before returning it.

Usage:
    url = upload_image("path/to/image.png", "subfolder/filename.jpg")

Requires:
    pip install pillow requests
    SUPABASE_URL and SUPABASE_ANON_KEY environment variables set
    (must point to the correct project — verify SUPABASE_URL before use)
"""

import os
import io
import requests
from PIL import Image

SUPABASE_URL = os.environ["SUPABASE_URL"]       # e.g. https://yourproject.supabase.co
SUPABASE_ANON_KEY = os.environ["SUPABASE_ANON_KEY"]
BUCKET = "sias-social-images"
MAX_BYTES = 8 * 1024 * 1024  # 8 MB platform cap


def verify_project_url(expected_ref: str) -> None:
    """
    Assert that SUPABASE_URL contains the expected project ref.
    Raises if the wrong project is configured.
    
    This check exists because multiple Supabase connectors can be active
    in the same environment. Same-service connectors are not interchangeable.
    Always verify the project ref explicitly before any upload.
    """
    if expected_ref not in SUPABASE_URL:
        raise EnvironmentError(
            f"SUPABASE_URL does not match expected project ref '{expected_ref}'. "
            f"Got: {SUPABASE_URL}. Check your environment configuration."
        )


def convert_to_jpeg(source_path: str, quality: int = 88) -> bytes:
    """Convert any PIL-supported image to JPEG bytes."""
    with Image.open(source_path) as img:
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return buf.getvalue()


def upload_image(source_path: str, dest_path: str, expected_project_ref: str) -> str:
    """
    Convert, validate, upload, and verify a source image.

    Args:
        source_path: Local path to source image (PNG, JPEG, etc.)
        dest_path: Destination path within the bucket (e.g. "account/2026-06-24-post.jpg")
        expected_project_ref: Project ref substring that must appear in SUPABASE_URL.

    Returns:
        Verified public URL string.

    Raises:
        EnvironmentError: If the wrong Supabase project is configured.
        ValueError: If the converted image exceeds the size cap.
        RuntimeError: If upload or URL verification fails.
    """
    # Step 1: Verify we're hitting the right project before doing anything
    verify_project_url(expected_project_ref)

    # Step 2: Convert to JPEG
    image_bytes = convert_to_jpeg(source_path)

    # Step 3: Size check
    if len(image_bytes) > MAX_BYTES:
        raise ValueError(
            f"Converted image is {len(image_bytes):,} bytes, exceeds {MAX_BYTES:,} byte cap. "
            "Reduce quality or source image dimensions."
        )

    # Step 4: Upload — plain POST, no x-upsert header
    # Using INSERT only to avoid hitting a missing UPDATE policy in RLS.
    upload_url = f"{SUPABASE_URL}/storage/v1/object/{BUCKET}/{dest_path}"
    headers = {
        "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
        "Content-Type": "image/jpeg",
    }
    response = requests.post(upload_url, headers=headers, data=image_bytes)

    if response.status_code != 200:
        raise RuntimeError(
            f"Upload failed: HTTP {response.status_code}. "
            f"Body: {response.text[:200]}. "
            "Check bucket name, anon key, and RLS INSERT policy."
        )

    # Step 5: Verify public URL
    public_url = f"{SUPABASE_URL}/storage/v1/object/public/{BUCKET}/{dest_path}"
    verify_response = requests.get(public_url)

    if verify_response.status_code != 200:
        raise RuntimeError(
            f"Public URL verification failed: HTTP {verify_response.status_code}. "
            f"URL: {public_url}"
        )

    content_type = verify_response.headers.get("Content-Type", "")
    if "image" not in content_type:
        raise RuntimeError(
            f"Public URL returned unexpected Content-Type: '{content_type}'. "
            "Expected image/jpeg."
        )

    return public_url


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 4:
        print("Usage: upload_image.py <source_path> <dest_path> <project_ref>")
        sys.exit(1)

    source, dest, project_ref = sys.argv[1], sys.argv[2], sys.argv[3]

    try:
        url = upload_image(source, dest, project_ref)
        print(f"SUCCESS: {url}")
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)
