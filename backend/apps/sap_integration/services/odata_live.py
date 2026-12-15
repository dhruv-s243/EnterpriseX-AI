from datetime import date
from typing import Any

from .base import BaseSAPConnector


class S4HANAODataConnector(BaseSAPConnector):
    """
    Placeholder connector for future live SAP S/4HANA OData v2/v4 integration.
    Intentionally raises NotImplementedError when invoked in local development without live SAP.
    """

    is_simulated: bool = False

    def __init__(self, base_url: str, client: str = "100", username: str = ""):
        self.base_url = base_url
        self.client = client
        self.username = username

    def _not_configured(self, method_name: str) -> None:
        raise NotImplementedError(
            f"Live SAP S/4HANA OData call '{method_name}' is not enabled in local laptop mode. "
            "Configure SAP_MODE=mock to use the simulated SAP ERP environment."
        )

    def get_inventory(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_inventory")

    def get_production_orders(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_production_orders")

    def get_equipment(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_equipment")

    def get_breakdowns(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_breakdowns")

    def get_maintenance_history(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_maintenance_history")

    def get_purchase_orders(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_purchase_orders")

    def get_purchase_requisitions(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_purchase_requisitions")

    def get_financial_summary(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_financial_summary")

    def get_sales_orders(self, **kwargs) -> dict[str, Any]:
        self._not_configured("get_sales_orders")

    def draft_work_order(self, **kwargs) -> dict[str, Any]:
        self._not_configured("draft_work_order")

    def approve_and_sync_work_order(self, **kwargs) -> dict[str, Any]:
        self._not_configured("approve_and_sync_work_order")

    def create_purchase_requisition_from_approval(self, **kwargs) -> dict[str, Any]:
        self._not_configured("create_purchase_requisition_from_approval")
