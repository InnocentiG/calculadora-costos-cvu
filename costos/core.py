"""Motor de cálculo para el análisis multiproducto CVU.

El módulo no depende de Streamlit ni de Pandas. Recibe diccionarios simples y
calcula resultados económicos e indicadores estimados de IVA.

Convenciones principales:
- Los precios de venta se convierten a valores netos de IVA para el CVU.
- Los costos se convierten a costo económico: importe neto + IVA no computable.
- Los costos variables financieros se restan después del resultado operativo.
- Los costos fijos corresponden al período seleccionado.
- La mezcla del punto de equilibrio se deriva de las unidades previstas por producto.
- El tratamiento de Ganancias es una clasificación orientativa, no una liquidación.
"""

from __future__ import annotations

from math import ceil, isfinite
from typing import Any, Iterable


VAT_RATES = (0.0, 2.5, 5.0, 10.5, 21.0, 27.0)


def _number(name: str, value: Any, *, minimum: float | None = None, maximum: float | None = None) -> float:
    """Convierte y valida un valor numérico finito."""
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{name}' debe ser un número.") from exc
    if not isfinite(result):
        raise ValueError(f"'{name}' debe ser un número finito.")
    if minimum is not None and result < minimum:
        raise ValueError(f"'{name}' no puede ser menor que {minimum}.")
    if maximum is not None and result > maximum:
        raise ValueError(f"'{name}' no puede ser mayor que {maximum}.")
    return result


def _ceil_units(value: float) -> int:
    return ceil(value - 1e-10)


def _mode_percentage(mode: Any, percentage: Any, label: str) -> float:
    """Interpreta los selectores No/Total/Parcial como una proporción 0..1."""
    normalized = str(mode or "No").strip().casefold()
    if normalized in {"no", "no corresponde", "no aplica"}:
        return 0.0
    if normalized in {"total", "sí", "si", "completo", "100%"}:
        return 1.0
    if normalized in {"parcial", "parte"}:
        return _number(f"porcentaje {label}", percentage, minimum=0, maximum=100) / 100
    raise ValueError(f"La opción de '{label}' no es válida.")


def _cost_tax_components(
    *,
    amount: Any,
    amount_includes_vat: Any,
    vat_rate: Any,
    invoice: Any,
    vat_credit_mode: Any,
    vat_credit_pct: Any,
    income_tax_mode: Any,
    income_tax_pct: Any,
    label: str,
) -> dict[str, float | bool]:
    """Devuelve costo económico, IVA asociado y deducción orientativa.

    Si no hay comprobante, el importe informado se interpreta como desembolso
    total sin desagregar IVA y no se reconoce crédito fiscal.
    """
    amount_value = _number(f"importe de {label}", amount, minimum=0)
    has_invoice = str(invoice or "Sí").strip().casefold() not in {"no", "sin factura", "sin comprobante"}
    rate = _number(f"alícuota de IVA de {label}", vat_rate or 0, minimum=0, maximum=100)

    if not has_invoice:
        net_amount = amount_value
        vat_amount = 0.0
        gross_amount = amount_value
        credit_pct = 0.0
        creditable_vat = 0.0
    else:
        if _mode_percentage(vat_credit_mode, vat_credit_pct, "IVA computable") > 0:
            credit_pct = _mode_percentage(vat_credit_mode, vat_credit_pct, "IVA computable")
        else:
            credit_pct = 0.0
        if bool(amount_includes_vat) and rate > 0:
            gross_amount = amount_value
            net_amount = gross_amount / (1 + rate / 100)
            vat_amount = gross_amount - net_amount
        else:
            net_amount = amount_value
            vat_amount = net_amount * rate / 100
            gross_amount = net_amount + vat_amount
        creditable_vat = vat_amount * credit_pct

    economic_cost = gross_amount - creditable_vat
    deductible_pct = _mode_percentage(income_tax_mode, income_tax_pct, "deducible en Ganancias")
    deductible_amount = economic_cost * deductible_pct

    return {
        "net_amount": net_amount,
        "vat_amount": vat_amount,
        "gross_amount": gross_amount,
        "vat_creditable_pct": credit_pct * 100,
        "vat_creditable": creditable_vat,
        "economic_cost": economic_cost,
        "income_tax_deductible_pct": deductible_pct * 100,
        "income_tax_deductible": deductible_amount,
        "has_invoice": has_invoice,
    }


def _sales_price(product: dict[str, Any], label: str) -> dict[str, float]:
    price_entered = _number(f"precio de {label}", product.get("price"), minimum=0)
    if price_entered <= 0:
        raise ValueError(f"El precio de venta de '{label}' debe ser mayor que cero.")
    vat_rate = _number(f"IVA de venta de {label}", product.get("sales_vat_rate", 21), minimum=0, maximum=100)
    includes_vat = bool(product.get("price_includes_vat", True))
    if includes_vat and vat_rate > 0:
        net_price = price_entered / (1 + vat_rate / 100)
        gross_price = price_entered
    else:
        net_price = price_entered
        gross_price = net_price * (1 + vat_rate / 100)
    vat_per_unit = gross_price - net_price
    return {
        "price_entered": price_entered,
        "price_includes_vat": includes_vat,
        "sales_vat_rate": vat_rate,
        "net_price": net_price,
        "gross_price": gross_price,
        "sales_vat_per_unit": vat_per_unit,
    }


def _applicable_products(cost: dict[str, Any], product_name: str) -> bool:
    selected = str(cost.get("product") or "Todos").strip()
    return selected.casefold() in {"todos", "todos los productos", "general", ""} or selected.casefold() == product_name.casefold()


def _is_financial(cost: dict[str, Any]) -> bool:
    """La clasificación explícita manda; si falta, se usa la función."""
    classification = str(cost.get("classification") or "").strip().casefold()
    if classification:
        return classification in {"financiero", "financiación", "financiacion"}
    function = str(cost.get("function") or "").strip().casefold()
    return function in {"financiación", "financiacion", "finanzas"}


def _cost_basis_amount(cost: dict[str, Any], *, basis_value: float) -> float:
    basis = str(cost.get("basis") or "Por unidad").strip().casefold()
    amount = _number(f"importe de {cost.get('name') or 'costo'}", cost.get("amount", 0), minimum=0)
    if basis in {"% ventas netas", "porcentaje sobre ventas netas", "porcentaje"}:
        return basis_value * amount / 100
    return amount


def _evaluate_cost(
    cost: dict[str, Any],
    *,
    basis_value: float,
    units: float,
    label: str,
) -> dict[str, Any]:
    """Calcula una línea; los conceptos unitarios se multiplican por unidades."""
    basis = str(cost.get("basis") or "Por unidad").strip().casefold()
    is_percentage = basis in {"% ventas netas", "porcentaje sobre ventas netas", "porcentaje"}
    raw_amount = _cost_basis_amount(cost, basis_value=basis_value)
    details = _cost_tax_components(
        amount=raw_amount,
        amount_includes_vat=cost.get("amount_includes_vat", True),
        vat_rate=cost.get("vat_rate", 0),
        invoice=cost.get("invoice", "Sí"),
        vat_credit_mode=cost.get("vat_credit_mode", "No"),
        vat_credit_pct=cost.get("vat_credit_pct", 100),
        income_tax_mode=cost.get("income_tax_mode", "No"),
        income_tax_pct=cost.get("income_tax_pct", 100),
        label=label,
    )
    multiplier = 1.0 if is_percentage else units
    return {
        **details,
        "raw_amount": raw_amount,
        "multiplier": multiplier,
        "economic_cost_total": float(details["economic_cost"]) * multiplier,
        "vat_creditable_total": float(details["vat_creditable"]) * multiplier,
        "income_tax_deductible_total": float(details["income_tax_deductible"]) * multiplier,
        "is_percentage": is_percentage,
    }


def calculate_business_model(
    *,
    products: Iterable[dict[str, Any]],
    variable_costs: Iterable[dict[str, Any]] = (),
    fixed_costs: Iterable[dict[str, Any]] = (),
    target_operating_profit: Any = 0,
    period: str = "Mensual",
) -> dict[str, Any]:
    """Calcula CVU multiproducto con detalle de impuestos estimados.

    Producto: name, price, price_includes_vat, sales_vat_rate, planned_units.
    Costo variable: name, product (o Todos), classification (Operativo/Financiero),
    basis (Por unidad/% ventas netas), amount y campos de IVA/Ganancias.
    Costo fijo: name, function, amount y campos de IVA/Ganancias.
    """
    product_rows = list(products)
    variable_rows = list(variable_costs)
    fixed_rows = list(fixed_costs)

    # Las filas completamente vacías del editor no se consideran conceptos.
    product_rows = [p for p in product_rows if str(p.get("name") or "").strip()]
    variable_rows = [c for c in variable_rows if str(c.get("name") or "").strip()]
    fixed_rows = [c for c in fixed_rows if str(c.get("name") or "").strip()]
    if not product_rows:
        raise ValueError("Agregá al menos un producto y asignale un nombre.")

    target_profit = _number("utilidad operativa objetivo", target_operating_profit)
    seen_names: set[str] = set()
    calculated_products: list[dict[str, Any]] = []
    total_sales_net = 0.0
    total_sales_gross = 0.0
    total_sales_vat = 0.0
    total_operating_variable = 0.0
    total_financial_variable = 0.0
    total_variable_vat_credit = 0.0
    total_variable_deductible = 0.0
    cost_breakdown: list[dict[str, Any]] = []

    for index, product in enumerate(product_rows, start=1):
        name = str(product.get("name") or f"Producto {index}").strip()
        if name.casefold() in seen_names:
            raise ValueError(f"El nombre de producto '{name}' está repetido. Usá nombres únicos.")
        seen_names.add(name.casefold())
        price = _sales_price(product, name)
        units = _number(f"unidades previstas de {name}", product.get("planned_units", 0), minimum=0)
        sales_net = price["net_price"] * units
        sales_gross = price["gross_price"] * units
        sales_vat = price["sales_vat_per_unit"] * units

        operating_costs = 0.0
        financial_costs = 0.0
        product_vat_credit = 0.0
        product_deductible = 0.0
        product_cost_rows: list[dict[str, Any]] = []

        for cost_index, cost in enumerate(variable_rows, start=1):
            if not _applicable_products(cost, name):
                continue
            cost_name = str(cost.get("name") or f"Costo variable {cost_index}").strip()
            line = _evaluate_cost(
                cost,
                basis_value=sales_net,
                units=units,
                label=f"{cost_name} de {name}",
            )
            is_financial = _is_financial(cost)
            if is_financial:
                financial_costs += line["economic_cost_total"]
                line_type = "Financiero"
            else:
                operating_costs += line["economic_cost_total"]
                line_type = "Operativo"
            product_vat_credit += line["vat_creditable_total"]
            product_deductible += line["income_tax_deductible_total"]
            product_cost_rows.append({"concept": cost_name, "classification": line_type, **line})
            cost_breakdown.append(
                {
                    "Producto": name,
                    "Concepto": cost_name,
                    "Clasificación": line_type,
                    "Función": str(cost.get("function") or "Otros"),
                    "Base": str(cost.get("basis") or "Por unidad"),
                    "Costo económico": line["economic_cost_total"],
                    "Crédito fiscal IVA": line["vat_creditable_total"],
                    "Potencialmente deducible": line["income_tax_deductible_total"],
                }
            )

        variable_operating_unit = operating_costs / units if units > 0 else 0.0
        contribution = sales_net - operating_costs
        contribution_unit = (price["net_price"] - variable_operating_unit) if units > 0 else None
        total_sales_net += sales_net
        total_sales_gross += sales_gross
        total_sales_vat += sales_vat
        total_operating_variable += operating_costs
        total_financial_variable += financial_costs
        total_variable_vat_credit += product_vat_credit
        total_variable_deductible += product_deductible
        calculated_products.append(
            {
                "name": name,
                **price,
                "planned_units": units,
                "sales_net": sales_net,
                "sales_gross": sales_gross,
                "sales_vat_debit": sales_vat,
                "operating_variable_costs": operating_costs,
                "financial_variable_costs": financial_costs,
                "operating_variable_cost_unit": variable_operating_unit,
                "contribution_total": contribution,
                "contribution_unit": contribution_unit,
                "contribution_ratio": (contribution / sales_net) if sales_net > 0 else None,
                "vat_creditable": product_vat_credit,
                "income_tax_deductible": product_deductible,
                "cost_details": product_cost_rows,
            }
        )

    if total_sales_net <= 0:
        raise ValueError("Las unidades previstas deben generar ventas netas mayores que cero.")

    # Los costos fijos son comunes a la empresa y corresponden al período elegido.
    fixed_by_function: dict[str, float] = {}
    fixed_operating = 0.0
    fixed_financial = 0.0
    fixed_vat_credit = 0.0
    fixed_deductible = 0.0
    fixed_details: list[dict[str, Any]] = []
    for index, cost in enumerate(fixed_rows, start=1):
        name = str(cost.get("name") or f"Costo fijo {index}").strip()
        function = str(cost.get("function") or "Otros").strip()
        line = _cost_tax_components(
            amount=cost.get("amount", 0),
            amount_includes_vat=cost.get("amount_includes_vat", True),
            vat_rate=cost.get("vat_rate", 0),
            invoice=cost.get("invoice", "Sí"),
            vat_credit_mode=cost.get("vat_credit_mode", "No"),
            vat_credit_pct=cost.get("vat_credit_pct", 100),
            income_tax_mode=cost.get("income_tax_mode", "No"),
            income_tax_pct=cost.get("income_tax_pct", 100),
            label=name,
        )
        amount_economic = float(line["economic_cost"])
        fixed_by_function[function] = fixed_by_function.get(function, 0.0) + amount_economic
        if _is_financial(cost):
            fixed_financial += amount_economic
        else:
            fixed_operating += amount_economic
        fixed_vat_credit += float(line["vat_creditable"])
        fixed_deductible += float(line["income_tax_deductible"])
        fixed_details.append(
            {
                "Concepto": name,
                "Clasificación": "Financiero" if _is_financial(cost) else "Operativo",
                "Función": function,
                "Costo económico": amount_economic,
                "Crédito fiscal IVA": float(line["vat_creditable"]),
                "Potencialmente deducible": float(line["income_tax_deductible"]),
            }
        )

    actual_contribution = total_sales_net - total_operating_variable
    operating_profit = actual_contribution - fixed_operating
    financial_cost_total = total_financial_variable + fixed_financial
    result_after_financing = operating_profit - financial_cost_total

    # La mezcla prevista se mantiene constante: las unidades de cada producto
    # crecen/reducen en la misma proporción para alcanzar el punto de equilibrio.
    contribution_ratio = actual_contribution / total_sales_net
    if actual_contribution > 0:
        break_even_scale = fixed_operating / actual_contribution
        break_even_sales_net = total_sales_net * break_even_scale
        target_scale = max(0.0, (fixed_operating + target_profit) / actual_contribution)
        break_even_product_units = {
            p["name"]: p["planned_units"] * break_even_scale for p in calculated_products
        }
        target_product_units = {
            p["name"]: p["planned_units"] * target_scale for p in calculated_products
        }
        target_sales_net = total_sales_net * target_scale
    else:
        break_even_scale = None
        break_even_sales_net = None
        target_scale = None
        break_even_product_units = {}
        target_product_units = {}
        target_sales_net = None

    safety_sales = (total_sales_net - break_even_sales_net) if break_even_sales_net is not None else None
    safety_ratio = (safety_sales / total_sales_net) if safety_sales is not None and total_sales_net > 0 else None
    total_vat_credit = total_variable_vat_credit + fixed_vat_credit
    income_tax_deductible_total = total_variable_deductible + fixed_deductible
    vat_estimated_difference = total_sales_vat - total_vat_credit

    return {
        "period": period,
        "products": calculated_products,
        "variable_cost_breakdown": cost_breakdown,
        "fixed_cost_breakdown": fixed_details,
        "fixed_by_function": fixed_by_function,
        "sales_net": total_sales_net,
        "sales_gross": total_sales_gross,
        "sales_vat_debit": total_sales_vat,
        "operating_variable_costs": total_operating_variable,
        "financial_variable_costs": total_financial_variable,
        "fixed_operating_costs": fixed_operating,
        "fixed_financial_costs": fixed_financial,
        "fixed_total_costs": fixed_operating + fixed_financial,
        "contribution_total": actual_contribution,
        "contribution_ratio": contribution_ratio,
        "operating_profit": operating_profit,
        "financial_cost_total": financial_cost_total,
        "result_after_financing": result_after_financing,
        "break_even_scale": break_even_scale,
        "break_even_sales_net": break_even_sales_net,
        "break_even_product_units": break_even_product_units,
        "safety_sales": safety_sales,
        "safety_ratio": safety_ratio,
        "target_operating_profit": target_profit,
        "target_scale": target_scale,
        "target_product_units": target_product_units,
        "target_sales_net": target_sales_net,
        "vat_creditable_total": total_vat_credit,
        "vat_estimated_difference": vat_estimated_difference,
        "income_tax_deductible_total": income_tax_deductible_total,
        "variable_vat_creditable": total_variable_vat_credit,
        "fixed_vat_creditable": fixed_vat_credit,
    }
