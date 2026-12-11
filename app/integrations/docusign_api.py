"""DocuSign eSignature adapter (Phase 2 signing flow)."""

from __future__ import annotations

import base64
import uuid

import httpx

from app.config import settings
from app.utils.errors import ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class DocuSignClient:
    def __init__(self) -> None:
        if not (settings.docusign_api_key and settings.docusign_account_id):
            raise ServiceUnavailableError("DocuSign is not configured")

    async def create_envelope(
        self,
        *,
        document_bytes: bytes,
        document_name: str,
        signer_email: str,
        signer_name: str,
        case_id: str,
    ) -> dict:
        url = (
            f"{settings.docusign_base_url.rstrip('/')}/v2.1/accounts/"
            f"{settings.docusign_account_id}/envelopes"
        )
        payload = {
            "emailSubject": "Please sign your demand letter",
            "documents": [
                {
                    "documentBase64": base64.b64encode(document_bytes).decode("ascii"),
                    "name": document_name,
                    "fileExtension": "pdf",
                    "documentId": "1",
                }
            ],
            "recipients": {
                "signers": [
                    {
                        "email": signer_email,
                        "name": signer_name,
                        "recipientId": "1",
                        "routingOrder": "1",
                        "tabs": {
                            "signHereTabs": [
                                {
                                    "documentId": "1",
                                    "pageNumber": "1",
                                    "xPosition": "100",
                                    "yPosition": "700",
                                }
                            ]
                        },
                    }
                ]
            },
            "customFields": {
                "textCustomFields": [
                    {"name": "caseId", "value": case_id, "required": "false"}
                ]
            },
            "status": "sent",
        }

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                response = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {settings.docusign_api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            logger.error("docusign_request_failed", error=str(exc))
            raise ServiceUnavailableError("E-signature service is unavailable") from exc

        if response.status_code >= 400:
            logger.error(
                "docusign_error",
                status_code=response.status_code,
                body=response.text[:300],
            )
            raise ServiceUnavailableError("DocuSign envelope creation failed")

        data = response.json()
        return {
            "envelope_id": data.get("envelopeId") or str(uuid.uuid4()),
            "status": data.get("status", "sent"),
            "uri": data.get("uri"),
        }
