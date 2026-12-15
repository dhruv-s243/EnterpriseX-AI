import os

from apps.sap_integration.models import SAPConnectionConfig

from .base import BaseSAPConnector
from .mock_sap import MockSAPService
from .odata_live import S4HANAODataConnector


def get_sap_service(actor=None) -> BaseSAPConnector:
    """
    Factory returning the active SAP ERP service implementation.
    Defaults to MockSAPService unless SAP_MODE=odata_live and an active ODATA_LIVE connection exists.
    """
    sap_mode = os.getenv("SAP_MODE", "mock").strip().lower()
    if sap_mode == "odata_live":
        conn = SAPConnectionConfig.objects.filter(
            is_active=True, mode=SAPConnectionConfig.Mode.ODATA_LIVE
        ).first()
        if conn:
            return S4HANAODataConnector(
                base_url=conn.base_url,
                client=conn.client,
                username=conn.username,
            )
    return MockSAPService(actor=actor)
