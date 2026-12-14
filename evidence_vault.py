"""
RakshaNet India 3.0 — Phase 4 (Step 27): SHA-256 Tamper-Proof Cybercrime Evidence Packet
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Pure Python Stdlib Cryptographic Integrity Seal + 1930 / I4C / Chakshu Filing Kit)

Creates verifiable, in-memory digital evidence packets for Indian cyber-fraud victims
without storing victim PII on disk, preserving chain-of-custody SHA-256 integrity.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

import scam_shield

IST = timezone(timedelta(hours=5, minutes=30))


def _canonical_hash(payload: Dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hex digest over canonical JSON."""
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def create_evidence_packet(
    raw_message: str,
    amount_lost_inr: float = 0.0,
    utr_or_txn_id: str = "",
    scam_channel: str = "WHATSAPP",
    attachments: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Build a tamper-proof SHA-256 sealed cybercrime evidence packet ready for
    1930 Helpline, cybercrime.gov.in (I4C), and Sanchar Saathi Chakshu reporting.
    """
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(IST)
    scan = scam_shield.analyze_scam_message(raw_message)

    clean_attachments: List[Dict[str, Any]] = []
    for att in attachments or []:
        clean_attachments.append({
            "filename": str(att.get("filename") or "evidence.bin")[:120],
            "sha256": str(att.get("sha256") or "")[:64],
            "size_bytes": int(att.get("size_bytes") or 0),
        })

    body: Dict[str, Any] = {
        "schema_version": "3.0-evidence",
        "captured_at_ist": now_ist.strftime("%d %b %Y, %I:%M:%S %p IST"),
        "captured_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scam_channel": (scam_channel or "WHATSAPP").upper().strip(),
        "detected_verdict": scan.get("verdict", "UNKNOWN"),
        "detected_category": scan.get("primary_category", "UNKNOWN"),
        "category_title": scan.get("category_title", ""),
        "risk_score": int(scan.get("risk_score", 0)),
        "amount_lost_inr": round(float(amount_lost_inr or 0.0), 2),
        "utr_or_txn_id": (utr_or_txn_id or "").strip()[:64],
        "raw_message_sha256": hashlib.sha256((raw_message or "").encode("utf-8")).hexdigest(),
        "raw_message_excerpt": (raw_message or "").strip()[:1000],
        "extracted_iocs": scan.get("iocs", {}),
        "red_flags": scan.get("red_flags", []),
        "attachments": clean_attachments,
        "generated_by": "RakshaNet India 3.0 (Solo Architect: Devansh Shukla)",
    }

    packet_sha256 = _canonical_hash(body)
    case_id = f"RN-IND-{now_ist.strftime('%Y%m%d')}-{packet_sha256[:6].upper()}"

    return {
        "ok": True,
        "case_id": case_id,
        "packet_sha256": packet_sha256,
        "evidence_body": body,
        "filing_portals": {
            "emergency_helpline": "1930",
            "i4c_portal": "https://cybercrime.gov.in",
            "chakshu_portal": "https://sancharsaathi.gov.in",
        },
    }


def verify_evidence_packet(packet: Dict[str, Any]) -> bool:
    """Verify cryptographic integrity of an evidence packet (returns False if tampered)."""
    if not isinstance(packet, dict):
        return False
    expected = str(packet.get("packet_sha256") or "")
    body = packet.get("evidence_body")
    if len(expected) != 64 or not isinstance(body, dict):
        return False
    actual = _canonical_hash(body)
    return actual == expected


def render_filing_kit_text(packet: Dict[str, Any]) -> str:
    """Render a clean, printable/copy-pasteable 1930 & cybercrime.gov.in Filing Kit."""
    body = packet.get("evidence_body") or {}
    iocs = body.get("extracted_iocs") or {}
    intact = verify_evidence_packet(packet)

    lines = [
        "=== RAKSHANET INDIA 3.0 — CYBERCRIME EVIDENCE & 1930 FILING KIT ===",
        f"Case Reference : {packet.get('case_id', 'N/A')}",
        f"Captured (IST) : {body.get('captured_at_ist', 'N/A')}",
        f"Integrity Seal : {packet.get('packet_sha256', 'N/A')} ({'VERIFIED INTACT' if intact else 'TAMPERED'})",
        f"Incident Type  : {body.get('category_title', 'Unknown')} [{body.get('detected_category', 'UNKNOWN')}]",
        f"Channel        : {body.get('scam_channel', 'N/A')}",
        f"Amount Lost    : ₹{body.get('amount_lost_inr', 0.0):,.2f}",
        f"UTR / Txn ID   : {body.get('utr_or_txn_id') or 'Not Provided'}",
    ]
    if iocs.get("upi_ids"):
        lines.append(f"Scammer UPI IDs: {', '.join(iocs['upi_ids'])}")
    if iocs.get("phone_numbers"):
        lines.append(f"Scammer Phones : {', '.join(iocs['phone_numbers'])}")
    if iocs.get("urls"):
        lines.append(f"Scammer URLs   : {', '.join(iocs['urls'])}")

    lines.extend([
        "",
        "GOLDEN-HOUR ACTION CHECKLIST (INDIA):",
        "1. CALL 1930 IMMEDIATELY — Share the 12-digit UTR/Transaction ID & amount to freeze recipient bank funds.",
        "2. FILE AT I4C PORTAL — Submit this summary + original screenshots at https://cybercrime.gov.in.",
        "3. REPORT ON CHAKSHU — Report the scammer phone number/SMS at https://sancharsaathi.gov.in.",
        "4. PRESERVE ORIGINALS — Do NOT delete the original SMS/WhatsApp chat or crop screenshots (preserves electronic evidence chain).",
        "",
        "Generated by RakshaNet India 3.0 — Built Solo by Devansh Shukla (Not Legal Advice).",
    ])
    return "\n".join(lines)


def _run_self_tests() -> None:
    sample_msg = (
        "Mumbai Police Cyber Crime: You are under Digital Arrest for FedEx drugs parcel. "
        "Transfer ₹25,000 immediately to RBI verification account scammer99@ybl or call +91 9876543210."
    )

    # Test 1: Create tamper-proof evidence packet
    pkt = create_evidence_packet(
        raw_message=sample_msg,
        amount_lost_inr=25000,
        utr_or_txn_id="434912345678",
        scam_channel="WHATSAPP",
        attachments=[{"filename": "chat_screenshot.png", "sha256": "a" * 64, "size_bytes": 142000}],
    )
    assert pkt["ok"] is True and pkt["case_id"].startswith("RN-IND-"), pkt
    assert len(pkt["packet_sha256"]) == 64, pkt

    # Test 2: Verify untampered packet passes integrity check
    assert verify_evidence_packet(pkt) is True, "Valid packet failed verification"

    # Test 3: Tampering with amount immediately fails integrity check
    tampered = json.loads(json.dumps(pkt))
    tampered["evidence_body"]["amount_lost_inr"] = 250000.0
    assert verify_evidence_packet(tampered) is False, "Tampered packet should fail verification"

    # Test 4: Auto-extracted scammer UPI & phone IOCs present
    iocs = pkt["evidence_body"]["extracted_iocs"]
    assert "scammer99@ybl" in iocs["upi_ids"] and "+919876543210" in iocs["phone_numbers"], iocs

    # Test 5: Filing kit text contains 1930, cybercrime.gov.in, Chakshu, UTR, SHA-256 & Devansh Shukla
    kit = render_filing_kit_text(pkt)
    for token in ("1930", "cybercrime.gov.in", "sancharsaathi.gov.in", "434912345678", "VERIFIED INTACT", "Devansh Shukla"):
        assert token in kit, f"Missing token in filing kit: {token}"

    print("EVIDENCE_VAULT_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
