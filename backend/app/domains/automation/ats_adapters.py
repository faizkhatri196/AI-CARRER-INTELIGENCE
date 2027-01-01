import os
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
import httpx


class SubmissionResult:
    def __init__(
        self,
        status: str,
        provider: str,
        confirmation_id: Optional[str] = None,
        handoff_url: Optional[str] = None,
        message: str = "",
        raw_response: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.status = status  # submitted | manual_handoff | failed
        self.provider = provider
        self.confirmation_id = confirmation_id
        self.handoff_url = handoff_url
        self.message = message
        self.raw_response = raw_response or {}


class ATSAdapter(ABC):
    provider_name: str = "base"

    @abstractmethod
    def submit_application(
        self,
        application: Dict[str, Any],
        resume_bytes: bytes,
        resume_filename: str,
        cover_letter_text: str,
    ) -> SubmissionResult:
        raise NotImplementedError


class LeverApplyAdapter(ATSAdapter):
    """
    Authorized Lever Postings Apply API adapter.
    Requires LEVER_APPLY_API_KEY and job metadata (lever_site / company_slug, posting_id).
    Never bypasses authentication or CAPTCHA.
    """

    provider_name = "lever"

    def submit_application(
        self,
        application: Dict[str, Any],
        resume_bytes: bytes,
        resume_filename: str,
        cover_letter_text: str,
    ) -> SubmissionResult:
        api_key = os.environ.get("LEVER_APPLY_API_KEY", "").strip()
        company_slug = (application.get("lever_site") or application.get("company_slug") or "").strip()
        posting_id = (application.get("lever_posting_id") or application.get("external_posting_id") or "").strip()
        original_url = application.get("original_url")

        if not api_key or not company_slug or not posting_id:
            return SubmissionResult(
                status="manual_handoff",
                provider=self.provider_name,
                handoff_url=original_url,
                message=(
                    "Lever API key or posting identifiers (lever_site, lever_posting_id) not configured. "
                    "Use manual handoff to submit directly on Lever."
                ),
            )

        url = f"https://api.lever.co/v0/postings/{company_slug}/{posting_id}"
        form_data = {
            "name": application.get("candidate_name") or "Candidate",
            "email": application.get("candidate_email") or "",
            "phone": application.get("candidate_phone") or "",
            "comments": cover_letter_text[:4000] if cover_letter_text else "",
            "source": "CareerLens AI",
        }
        files = {
            "resume": (resume_filename or "resume.pdf", resume_bytes, "application/pdf"),
        }

        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(url, params={"key": api_key}, data=form_data, files=files)
            if resp.status_code in (200, 201):
                body = resp.json() if resp.content else {}
                return SubmissionResult(
                    status="submitted",
                    provider=self.provider_name,
                    confirmation_id=body.get("applicationId") or body.get("id") or f"lever_{posting_id}",
                    message="Application submitted via Lever Postings API.",
                    raw_response=body,
                )
            return SubmissionResult(
                status="failed",
                provider=self.provider_name,
                handoff_url=original_url,
                message=f"Lever API returned HTTP {resp.status_code}: {resp.text[:250]}",
            )
        except Exception as exc:
            return SubmissionResult(
                status="failed",
                provider=self.provider_name,
                handoff_url=original_url,
                message=f"Lever API request failed: {exc}",
            )


class ManualHandoffAdapter(ATSAdapter):
    """
    Safe manual handoff for providers without an authorized submission API.
    """

    provider_name = "manual_handoff"

    def submit_application(
        self,
        application: Dict[str, Any],
        resume_bytes: bytes,
        resume_filename: str,
        cover_letter_text: str,
    ) -> SubmissionResult:
        return SubmissionResult(
            status="manual_handoff",
            provider=self.provider_name,
            handoff_url=application.get("original_url"),
            message="No authorized ATS API integration for this destination; prepared for candidate manual handoff.",
        )


def get_ats_adapter(provider: Optional[str]) -> ATSAdapter:
    p = (provider or "").strip().lower()
    if p == "lever":
        return LeverApplyAdapter()
    return ManualHandoffAdapter()
