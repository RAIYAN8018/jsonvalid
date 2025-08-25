import json
import time
import io
import os
import zipfile
import streamlit as st
from typing import Any, Dict, List, Tuple
from chatbot_setup import process_records_parallel, gpt_translate_text, QuotaExceededException

st.set_page_config(page_title="Q/A Validator", layout="wide")
st.title("JSON Question-Answer Validator & Fixer (Multi-file + ZIP)")

# ---------------------------
# Config (optional)
# ---------------------------
# If True and you're running locally, also write outputs to ./download/<filename>.json
SAVE_TO_LOCAL_DOWNLOAD_DIR = False
LOCAL_DOWNLOAD_DIR = "download"

# ---------------------------
# Helpers
# ---------------------------
def _is_record_like(x: Any) -> bool:
    return isinstance(x, dict)

def _flatten_uploaded_json(obj: Any) -> List[Dict[str, Any]]:
    """
    Accepts:
      - list of dicts -> returns as-is
      - dict of records -> returns list(dict.values())
      - single dict (single record) -> [dict]
    """
    if isinstance(obj, list):
        return [r for r in obj if _is_record_like(r)]
    if isinstance(obj, dict):
        vals = list(obj.values())
        if vals and all(isinstance(v, dict) for v in vals):
            return vals
        return [obj]
    return []

def _is_new_upload(prev_names: Tuple[str, ...], new_files) -> bool:
    new_names = tuple(sorted([f.name for f in (new_files or [])]))
    return new_names != prev_names

def _derive_output_names(uploaded_name: str) -> Tuple[str, str]:
    """Return (original_name, english_name) given an input JSON filename."""
    if uploaded_name.lower().endswith(".json"):
        base_no_ext = uploaded_name[:-5]
        return uploaded_name, f"{base_no_ext}_en.json"
    return f"{uploaded_name}.json", f"{uploaded_name}_en.json"

def _ensure_local_download_dir():
    if SAVE_TO_LOCAL_DOWNLOAD_DIR:
        os.makedirs(LOCAL_DOWNLOAD_DIR, exist_ok=True)

def _save_json_local(filename: str, data_obj: Any):
    if not SAVE_TO_LOCAL_DOWNLOAD_DIR:
        return
    _ensure_local_download_dir()
    path = os.path.join(LOCAL_DOWNLOAD_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data_obj, f, indent=2, ensure_ascii=False)

def _unique_name(desired: str, existing: set) -> str:
    """Ensure filename uniqueness (e.g., data.json, data (1).json, data (2).json...)."""
    if desired not in existing:
        return desired
    if desired.lower().endswith(".json"):
        stem = desired[:-5]
        ext = ".json"
    else:
        stem = desired
        ext = ""
    i = 1
    while True:
        candidate = f"{stem} ({i}){ext}"
        if candidate not in existing:
            return candidate
        i += 1

def _load_json_from_bytes(b: bytes, source_name: str) -> List[Dict[str, Any]]:
    """Decode bytes as JSON, flatten to list of records. Returns [] on failure with a Streamlit warning."""
    try:
        # Handle BOM and typical UTF-8: 'utf-8-sig' will strip BOM if present
        text = b.decode("utf-8-sig", errors="replace")
        data = json.loads(text)
        flattened = _flatten_uploaded_json(data)
        if not flattened:
            st.warning(f"⚠️ {source_name}: no valid records found (skipped).")
        return flattened
    except json.JSONDecodeError as e:
        st.error(f"❌ {source_name}: invalid JSON — {str(e)}")
        return []
    except Exception as e:
        st.error(f"❌ {source_name}: error loading JSON — {str(e)}")
        return []

# ---------------------------
# Session state
# ---------------------------
for key, default in [
    ("original_data_by_file", {}),   # { output_filename: [records] }
    ("processed_data_by_file", {}),  # { output_filename: [processed] }
    ("processed_en_by_file", {}),    # { output_filename: [processed_en] }
    ("last_uploaded_names", tuple()),
    ("quota_exceeded", None),
]:
    if key not in st.session_state:
        st.session_state[key] = default

def display_quota_exceeded_message():
    st.error("🚨 **QUOTA EXCEEDED** 🚨")
    st.markdown("""
    ### ❌ OpenAI API Quota Limit Reached
    
    **Your OpenAI API usage limit has been exceeded.**
    
    #### 🔧 **Immediate Actions Required:**
    1. Check billing & usage at the OpenAI Platform
    2. Add credits / verify payment method
    3. Retry after resolving billing
    
    ⏳ Processing has been paused; partial results are preserved.
    """)
    if st.button("🔄 Reset Session (After Fixing Billing)", type="primary"):
        # Keep uploaded data; clear results so you can restart
        st.session_state["processed_data_by_file"] = {}
        st.session_state["processed_en_by_file"] = {}
        st.session_state["quota_exceeded"] = None
        st.rerun()

# ---------------------------
# Upload (multi-file JSON + ZIP)
# ---------------------------
uploaded_files = st.file_uploader(
    "Upload one or more JSON or ZIP files",
    type=["json", "zip"],
    accept_multiple_files=True
)

# Only load when it's a new set of files
if _is_new_upload(st.session_state["last_uploaded_names"], uploaded_files):
    try:
        original_map = {}  # maps desired output JSON filename -> records
        names = []
        existing_names = set()

        for uf in (uploaded_files or []):
            names.append(uf.name)

            if uf.name.lower().endswith(".json"):
                # Single JSON file
                data_bytes = uf.getvalue()
                flattened = _load_json_from_bytes(data_bytes, uf.name)
                if flattened:
                    out_name = _unique_name(uf.name, existing_names)
                    existing_names.add(out_name)
                    original_map[out_name] = flattened
            elif uf.name.lower().endswith(".zip"):
                # ZIP file containing JSON files
                try:
                    zbytes = uf.getvalue()
                    with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
                        members = [m for m in zf.infolist() if not m.is_dir() and m.filename.lower().endswith(".json")]
                        if not members:
                            st.warning(f"⚠️ {uf.name}: no JSON files found inside (skipped).")
                        for zi in members:
                            try:
                                with zf.open(zi, "r") as f:
                                    content = f.read()
                                entry_name_base = os.path.basename(zi.filename) or zi.filename
                                out_name = _unique_name(entry_name_base, existing_names)
                                flattened = _load_json_from_bytes(content, f"{uf.name}::{zi.filename}")
                                if flattened:
                                    existing_names.add(out_name)
                                    original_map[out_name] = flattened
                            except Exception as e:
                                st.error(f"❌ {uf.name}::{zi.filename}: error reading entry — {str(e)}")
                except zipfile.BadZipFile:
                    st.error(f"❌ {uf.name}: not a valid ZIP archive.")
                except Exception as e:
                    st.error(f"❌ {uf.name}: error opening ZIP — {str(e)}")
            else:
                st.warning(f"⚠️ Unsupported file type: {uf.name} (skipped).")

        st.session_state["original_data_by_file"] = original_map
        st.session_state["processed_data_by_file"] = {}
        st.session_state["processed_en_by_file"] = {}
        st.session_state["quota_exceeded"] = None
        st.session_state["last_uploaded_names"] = tuple(sorted(names))

        if original_map:
            st.success(f"✅ Loaded {len(original_map)} JSON file(s) (including ZIP contents).")
        else:
            st.info("Please upload at least one valid JSON (direct or inside a ZIP).")

    except Exception as e:
        st.error(f"❌ Error during upload: {str(e)}")

# Quota handling
if st.session_state.get("quota_exceeded"):
    display_quota_exceeded_message()
    st.stop()

# Show originals per file
if st.session_state["original_data_by_file"]:
    st.subheader("📄 Original Data (by file)")
    for fname, records in st.session_state["original_data_by_file"].items():
        with st.expander(f"🔹 {fname} — {len(records)} record(s)", expanded=False):
            st.json(records)

# ---------------------------
# Processing (all files)
# ---------------------------
if st.button("🚀 Start Processing All", disabled=not st.session_state["original_data_by_file"]):
    if not st.session_state["processed_data_by_file"]:
        st.info("🔄 Starting validation & correction...")
        file_names = list(st.session_state["original_data_by_file"].keys())
        total_files = len(file_names)

        file_progress = st.progress(0.0)
        status_text = st.empty()

        try:
            for idx, fname in enumerate(file_names, start=1):
                records = st.session_state["original_data_by_file"][fname]
                status_text.text(f"Processing file {idx}/{total_files}: {fname} ({len(records)} records)")

                # Validate & correct
                try:
                    processed = process_records_parallel(records, max_workers=5)
                    st.session_state["processed_data_by_file"][fname] = processed
                except QuotaExceededException as e:
                    st.session_state["quota_exceeded"] = str(e)
                    st.rerun()

                # Translate to English
                st.info(f"🌐 Translating {fname} to English...")
                processed_en: List[Dict[str, Any]] = []
                try:
                    tr_prog = st.progress(0.0)
                    for i, rec in enumerate(processed):
                        try:
                            translated = gpt_translate_text(rec, "English")
                            processed_en.append(translated)
                        except QuotaExceededException as e:
                            st.session_state["quota_exceeded"] = str(e)
                            st.session_state["processed_en_by_file"][fname] = processed_en
                            st.rerun()
                        tr_prog.progress((i + 1) / max(len(processed), 1))
                except QuotaExceededException as e:
                    st.session_state["quota_exceeded"] = str(e)
                    st.rerun()

                st.session_state["processed_en_by_file"][fname] = processed_en

                # Optionally save to local ./download
                original_name, english_name = _derive_output_names(fname)
                _save_json_local(original_name, processed)
                _save_json_local(english_name, processed_en)

                file_progress.progress(idx / max(total_files, 1))

            status_text.text("✅ All files processed successfully!")
            st.success("Done!")

        except QuotaExceededException as e:
            st.session_state["quota_exceeded"] = str(e)
            st.rerun()
    else:
        st.info("✅ Already processed. See results below.")

# ---------------------------
# Results & Downloads
# ---------------------------
if st.session_state["processed_data_by_file"]:
    st.subheader("✅ Processed Data (by file)")

    # Per-file panels & per-file downloads
    for fname in st.session_state["processed_data_by_file"].keys():
        processed = st.session_state["processed_data_by_file"].get(fname, [])
        processed_en = st.session_state["processed_en_by_file"].get(fname, [])
        original_name, english_name = _derive_output_names(fname)

        with st.expander(f"🔹 {fname} — Processed", expanded=False):
            with st.expander("View Processed (Original Language)", expanded=False):
                st.json(processed)
            if processed_en:
                with st.expander("🌐 View Processed (English Preview)", expanded=False):
                    st.json(processed_en)

            # Per-file download buttons
            col1, col2 = st.columns(2)
            with col1:
                st.download_button(
                    f"📄 Download {original_name}",
                    data=json.dumps(processed, indent=2, ensure_ascii=False),
                    file_name=original_name,
                    mime="application/json",
                )
            with col2:
                if processed_en:
                    st.download_button(
                        f"🌐 Download {english_name}",
                        data=json.dumps(processed_en, indent=2, ensure_ascii=False),
                        file_name=english_name,
                        mime="application/json",
                    )
                else:
                    st.button("🌐 English Translation Unavailable", disabled=True)

    # Build a ZIP containing all outputs
    st.subheader("📦 Download All Results as ZIP")
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname, processed in st.session_state["processed_data_by_file"].items():
            processed_en = st.session_state["processed_en_by_file"].get(fname, [])
            original_name, english_name = _derive_output_names(fname)

            zf.writestr(original_name, json.dumps(processed, indent=2, ensure_ascii=False))
            if processed_en:
                zf.writestr(english_name, json.dumps(processed_en, indent=2, ensure_ascii=False))

    zip_buf.seek(0)
    st.download_button(
        "⬇️ Download All (ZIP)",
        data=zip_buf.getvalue(),
        file_name="corrected_batch.zip",
        mime="application/zip",
        help="A zip containing all corrected JSONs (original language + English variants)"
    )

# ---------------------------
# Instructions / Footer
# ---------------------------
if not st.session_state["original_data_by_file"]:
    st.subheader("📋 Instructions")
    st.write("""
    - Upload multiple `.json` files and/or `.zip` files (containing `.json` files)
    - Click **Start Processing All** to validate/correct and translate each file
    - Download each file individually or as one ZIP
    - (Optional) Save to server `./download` by toggling SAVE_TO_LOCAL_DOWNLOAD_DIR in the code
    """)

st.markdown("---")
st.markdown("### 🆘 Notes")
col1, col2 = st.columns(2)
with col1:
    with st.expander("🔑 API Key & Authentication Issues"):
        st.write("""
        - Ensure `.env` has `OPENAI_API_KEY=...`
        - Verify the key is valid and active
        - Regenerate key if needed
        """)
with col2:
    with st.expander("💳 Quota & Billing"):
        st.write("""
        - Monitor usage and add credits when needed
        - This app pauses processing when quota is exceeded
        - Partial results remain available for download
        """)
