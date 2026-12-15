from abc import ABC, abstractmethod
from datetime import date
from typing import Any


class BaseSAPConnector(ABC):
    """
    Abstract interface for SAP S/4HANA ERP operations.
    AI agents, analytics, and automation workflows depend strictly on this interface
    so mock services can be swapped for live SAP OData APIs without rewriting consumers.
    """

    is_simulated: bool = True

    @abstractmethod
    def get_inventory(
        self,
        *,
        plant_code: str | None = None,
        material_number: str | None = None,
        low_stock_only: bool = False,
    ) -> dict[str, Any]:
        """Return inventory stock records with reorder status."""

    @abstractmethod
    def get_production_orders(
        self,
        *,
        plant_code: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        """Return SAP PP production orders with planned vs. actual quantities."""

    @abstractmethod
    def get_equipment(
        self,
        *,
        plant_code: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        """Return SAP PM equipment master records."""

    @abstractmethod
    def get_breakdowns(
        self,
        *,
        equipment_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        """Return equipment breakdown and downtime records."""

    @abstractmethod
    def get_maintenance_history(self, *, equipment_id: str | None = None) -> dict[str, Any]:
        """Return historical maintenance interventions for equipment."""

    @abstractmethod
    def get_purchase_orders(
        self,
        *,
        plant_code: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        """Return SAP MM purchase orders."""

    @abstractmethod
    def get_purchase_requisitions(
        self,
        *,
        plant_code: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        """Return SAP MM purchase requisitions."""

    @abstractmethod
    def get_financial_summary(self, *, plant_code: str | None = None) -> dict[str, Any]:
        """Return SAP FI invoices, expenses, and financial summary."""

    @abstractmethod
    def get_sales_orders(self, *, status: str | None = None) -> dict[str, Any]:
        """Return SAP SD sales orders and delivery status."""

    @abstractmethod
    def draft_work_order(
        self,
        *,
        equipment_id: str,
        title: str,
        description: str,
        priority: str = "HIGH",
        order_type: str = "PM01_CORRECTIVE",
        recommended_actions: list[str] | None = None,
        estimated_cost: float = 0.0,
        estimated_hours: float = 2.0,
        requested_by_email: str = "system@enterprisex.local",
        notification_number: str | None = None,
    ) -> dict[str, Any]:
        """Prepare a maintenance work-order draft pending human approval."""

    @abstractmethod
    def approve_and_sync_work_order(
        self,
        *,
        work_order_number: str,
        approved_by_email: str,
        approval_reference: str,
    ) -> dict[str, Any]:
        """Execute an approved maintenance work order creation in SAP PM."""

    @abstractmethod
    def create_purchase_requisition_from_approval(
        self,
        *,
        material_number: str,
        plant_code: str,
        quantity: float,
        required_date: date,
        requested_by_email: str,
        approved_by_email: str,
        approval_reference: str,
    ) -> dict[str, Any]:
        """Create an approved purchase requisition in SAP MM."""
