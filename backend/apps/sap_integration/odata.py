import re
from typing import Any

from django.db.models import QuerySet
from rest_framework.exceptions import ValidationError

FILTER_EXPR_RE = re.compile(
    r"^(?P<field>[a-zA-Z_][a-zA-Z0-9_]*)\s+(?P<op>eq|ne|gt|ge|lt|le)\s+(?P<value>.+)$"
)


def format_odata_collection(
    results: list[dict[str, Any]],
    *,
    total_count: int | None = None,
    is_simulated: bool = True,
    entity_set: str = "",
) -> dict[str, Any]:
    """Format a list response in SAP S/4HANA OData v2 envelope style."""
    return {
        "d": {
            "results": results,
            "__count": str(total_count if total_count is not None else len(results)),
            "__metadata": {
                "entity_set": entity_set,
                "is_simulated": is_simulated,
                "sap_source": "MOCK_SAP_S4HANA" if is_simulated else "SAP_S4HANA_ODATA",
            },
        }
    }


def format_odata_entity(
    item: dict[str, Any],
    *,
    is_simulated: bool = True,
    entity_type: str = "",
) -> dict[str, Any]:
    """Format a single entity response in SAP S/4HANA OData v2 envelope style."""
    return {
        "d": {
            **item,
            "__metadata": {
                "type": entity_type,
                "is_simulated": is_simulated,
                "sap_source": "MOCK_SAP_S4HANA" if is_simulated else "SAP_S4HANA_ODATA",
            },
        }
    }


def _strip_odata_quotes(raw: str) -> Any:
    val = raw.strip()
    if (val.startswith("'") and val.endswith("'")) or (val.startswith('"') and val.endswith('"')):
        return val[1:-1]
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    return val


def apply_odata_query(
    request,
    queryset: QuerySet,
    *,
    allowed_filters: dict[str, str] | None = None,
    allowed_order_fields: set[str] | None = None,
    default_top: int = 50,
    max_top: int = 200,
) -> tuple[QuerySet, int]:
    """
    Safely apply OData $filter, $orderby, $skip, and $top parameters using allowlists.
    Returns (sliced_queryset, total_count_before_pagination).
    """
    allowed_filters = allowed_filters or {}
    allowed_order_fields = allowed_order_fields or set()

    filter_param = request.query_params.get("$filter", "").strip()
    if filter_param:
        clauses = [c.strip() for c in filter_param.split(" and ") if c.strip()]
        for clause in clauses:
            match = FILTER_EXPR_RE.match(clause)
            if not match:
                raise ValidationError({"$filter": f"Unsupported $filter clause: {clause}"})
            field_alias = match.group("field")
            op = match.group("op")
            raw_val = _strip_odata_quotes(match.group("value"))
            orm_field = allowed_filters.get(field_alias)
            if not orm_field:
                raise ValidationError({"$filter": f"Filtering by '{field_alias}' is not allowed."})

            if op == "eq":
                queryset = queryset.filter(**{orm_field: raw_val})
            elif op == "ne":
                queryset = queryset.exclude(**{orm_field: raw_val})
            elif op in {"gt", "ge", "lt", "le"}:
                lookup_map = {"gt": "gt", "ge": "gte", "lt": "lt", "le": "lte"}
                queryset = queryset.filter(**{f"{orm_field}__{lookup_map[op]}": raw_val})

    orderby_param = request.query_params.get("$orderby", "").strip()
    if orderby_param:
        order_terms = []
        for token in orderby_param.split(","):
            parts = token.strip().split()
            if not parts:
                continue
            field_name = parts[0]
            direction = parts[1].lower() if len(parts) > 1 else "asc"
            if field_name not in allowed_order_fields or direction not in {"asc", "desc"}:
                raise ValidationError({"$orderby": f"Invalid $orderby term: {token}"})
            order_terms.append(f"-{field_name}" if direction == "desc" else field_name)
        if order_terms:
            queryset = queryset.order_by(*order_terms)

    total_count = queryset.count()

    try:
        skip = max(0, int(request.query_params.get("$skip", 0)))
    except ValueError as exc:
        raise ValidationError({"$skip": "Must be a non-negative integer."}) from exc

    try:
        top = int(request.query_params.get("$top", default_top))
    except ValueError as exc:
        raise ValidationError({"$top": "Must be a positive integer."}) from exc

    if top < 1 or top > max_top:
        raise ValidationError({"$top": f"Must be between 1 and {max_top}."})

    return queryset[skip : skip + top], total_count
