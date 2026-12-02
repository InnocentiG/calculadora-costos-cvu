from __future__ import annotations

from copy import deepcopy
import hashlib

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from costos import calculate_business_model


st.set_page_config(page_title="Calculadora de costos | CVU", page_icon="📊", layout="wide")

st.title("Calculadora de costos")
st.caption("Análisis multiproducto · Costeo variable · Punto de equilibrio · IVA estimado")
st.info(
    "Cargá los productos y conceptos de tu empresa. Los importes deben estar expresados en una misma moneda "
    "y corresponder al período elegido. Los resultados son una herramienta de análisis gerencial, no una liquidación impositiva."
)


# -----------------------------------------------------------------------------
# Formato y utilidades de interfaz
# -----------------------------------------------------------------------------
def formatted_number(value: float | int | None) -> str:
    """Muestra hasta dos decimales, omitiendo los ceros finales."""
    if value is None:
        return "—"
    number = float(value)
    if abs(number) < 0.005:
        number = 0.0
    formatted = f"{number:,.2f}".rstrip("0").rstrip(".")
    return formatted.replace(",", "X").replace(".", ",").replace("X", ".")


def money(value: float | int | None) -> str:
    return "—" if value is None else "$ " + formatted_number(value)


def percent(value: float | None) -> str:
    return "—" if value is None else f"{formatted_number(value * 100)}%"


def clean_text(value: object, default: str = "") -> str:
    if value is None or pd.isna(value):
        return default
    return str(value).strip() or default


def clean_number(value: object, default: float = 0.0) -> float:
    if value is None or pd.isna(value):
        return default
    return float(value)


def dataframe_records(frame: pd.DataFrame) -> list[dict]:
    return frame.astype(object).where(pd.notna(frame), None).to_dict(orient="records")


def products_from_frame(frame: pd.DataFrame) -> list[dict]:
    products = []
    for row in dataframe_records(frame):
        name = clean_text(row.get("Producto"))
        if not name:
            continue
        products.append(
            {
                "name": name,
                "price": clean_number(row.get("Precio ingresado")),
                "price_includes_vat": clean_text(row.get("Precio incluye IVA"), "Sí") == "Sí",
                "sales_vat_rate": clean_number(row.get("IVA de venta (%)"), 21.0),
                "planned_units": clean_number(row.get("Unidades previstas")),
            }
        )
    return products


def variable_costs_from_frame(
    frame: pd.DataFrame,
    vat_credit_percentages: dict[int, float] | None = None,
    income_tax_percentages: dict[int, float] | None = None,
) -> list[dict]:
    costs = []
    vat_credit_percentages = vat_credit_percentages or {}
    income_tax_percentages = income_tax_percentages or {}
    for index, row in enumerate(dataframe_records(frame)):
        name = clean_text(row.get("Concepto"))
        if not name:
            continue
        costs.append(
            {
                "name": name,
                "product": clean_text(row.get("Producto"), "Todos"),
                "classification": clean_text(row.get("Clasificación"), "Operativo"),
                "function": clean_text(row.get("Función"), "Otros"),
                "basis": clean_text(row.get("Base de cálculo"), "Por unidad"),
                "amount": clean_number(row.get("Importe")),
                "amount_includes_vat": clean_text(row.get("Importe incluye IVA"), "Sí") == "Sí",
                "vat_rate": clean_number(row.get("Alícuota IVA (%)")),
                "invoice": clean_text(row.get("Comprobante"), "Con factura"),
                "vat_credit_mode": clean_text(row.get("Crédito fiscal IVA"), "No"),
                "vat_credit_pct": clean_number(vat_credit_percentages.get(index), 0.0),
                "income_tax_mode": clean_text(row.get("Deducible Ganancias"), "No"),
                "income_tax_pct": clean_number(income_tax_percentages.get(index), 0.0),
            }
        )
    return costs


def fixed_costs_from_frame(
    frame: pd.DataFrame,
    vat_credit_percentages: dict[int, float] | None = None,
    income_tax_percentages: dict[int, float] | None = None,
) -> list[dict]:
    costs = []
    vat_credit_percentages = vat_credit_percentages or {}
    income_tax_percentages = income_tax_percentages or {}
    for index, row in enumerate(dataframe_records(frame)):
        name = clean_text(row.get("Concepto"))
        if not name:
            continue
        costs.append(
            {
                "name": name,
                "classification": clean_text(row.get("Clasificación")),
                "function": clean_text(row.get("Función"), "Otros"),
                "amount": clean_number(row.get("Importe del período")),
                "amount_includes_vat": clean_text(row.get("Importe incluye IVA"), "Sí") == "Sí",
                "vat_rate": clean_number(row.get("Alícuota IVA (%)")),
                "invoice": clean_text(row.get("Comprobante"), "Con factura"),
                "vat_credit_mode": clean_text(row.get("Crédito fiscal IVA"), "No"),
                "vat_credit_pct": clean_number(vat_credit_percentages.get(index), 0.0),
                "income_tax_mode": clean_text(row.get("Deducible Ganancias"), "No"),
                "income_tax_pct": clean_number(income_tax_percentages.get(index), 0.0),
            }
        )
    return costs


def render_partial_percentage_inputs(
    frame: pd.DataFrame,
    *,
    section_key: str,
    identity_columns: list[str],
) -> tuple[dict[int, float], dict[int, float]]:
    """Solicita porcentajes solo para filas cuyo tratamiento fue marcado como Parcial."""
    vat_percentages: dict[int, float] = {}
    income_tax_percentages: dict[int, float] = {}
    rows = dataframe_records(frame)

    # Mantiene claves estables mientras el usuario edita otros campos de la fila.
    occurrences: dict[tuple[str, ...], int] = {}
    partial_items: list[tuple[int, dict, str, bool, bool]] = []
    incomplete_fields: list[str] = []
    for index, row in enumerate(rows):
        name = clean_text(row.get("Concepto"))
        if not name:
            continue
        identity = tuple(clean_text(row.get(column)) for column in identity_columns)
        occurrence = occurrences.get(identity, 0)
        occurrences[identity] = occurrence + 1
        digest = hashlib.sha1(repr((identity, occurrence)).encode("utf-8")).hexdigest()[:12]
        row_key = f"{section_key}_{digest}"
        needs_vat_pct = (
            clean_text(row.get("Crédito fiscal IVA"), "No") == "Parcial"
            and clean_text(row.get("Comprobante"), "Con factura") == "Con factura"
        )
        needs_income_pct = clean_text(row.get("Deducible Ganancias"), "No") == "Parcial"
        if needs_vat_pct or needs_income_pct:
            partial_items.append((index, row, row_key, needs_vat_pct, needs_income_pct))

    if not partial_items:
        return vat_percentages, income_tax_percentages

    with st.expander("Completar porcentajes parciales", expanded=True):
        st.caption(
            "Estos campos aparecen únicamente para los conceptos que marcaste como «Parcial». "
            "Ingresá una proporción (por ejemplo, 50), no una alícuota de impuesto."
        )
        for index, row, row_key, needs_vat_pct, needs_income_pct in partial_items:
            name = clean_text(row.get("Concepto"))
            context = clean_text(row.get("Producto"))
            if context:
                context = f" · {context}"
            st.markdown(f"**{name}**{context}")
            active_fields = int(needs_vat_pct) + int(needs_income_pct)
            cols = st.columns(active_fields)
            col_index = 0
            if needs_vat_pct:
                key = f"{row_key}_vat_pct"
                with cols[col_index]:
                    vat_percentages[index] = st.number_input(
                        "Parte del IVA facturado computable (%)",
                        min_value=0.0,
                        max_value=100.0,
                        value=0.0,
                        step=5.0,
                        format="%.15g",
                        key=key,
                        help=(
                            "Ingresá qué porcentaje del IVA facturado podés computar. "
                            "Ejemplo: con una alícuota del 21% y un crédito computable del 50%, ingresá 50. "
                            "La aplicación calcula automáticamente el 50% del IVA; no ingreses 10,5."
                        ),
                    )
                col_index += 1
            if needs_income_pct:
                key = f"{row_key}_income_tax_pct"
                with cols[col_index]:
                    income_tax_percentages[index] = st.number_input(
                        "Parte del costo deducible en Ganancias (%)",
                        min_value=0.0,
                        max_value=100.0,
                        value=0.0,
                        step=5.0,
                        format="%.15g",
                        key=key,
                        help=(
                            "Indicá qué porcentaje del costo económico considerás deducible en Ganancias. "
                            "No ingreses la tasa del impuesto a las Ganancias. "
                            "Ejemplo: si el 70% del gasto es deducible, ingresá 70."
                        ),
                    )

            if needs_vat_pct and vat_percentages.get(index, 0.0) == 0:
                incomplete_fields.append(f"IVA computable de {name}")
            if needs_income_pct and income_tax_percentages.get(index, 0.0) == 0:
                incomplete_fields.append(f"deducibilidad en Ganancias de {name}")

        if incomplete_fields:
            st.warning(
                "Hay campos marcados como «Parcial» que siguen en 0%. "
                "Mientras no los completes, el cálculo considera que no hay proporción computable o deducible: "
                + "; ".join(incomplete_fields)
                + ". Si corresponde 0%, seleccioná «No» en la tabla."
            )

    return vat_percentages, income_tax_percentages

def make_break_even_chart(result: dict) -> go.Figure | None:
    if result["break_even_scale"] is None:
        return None
    break_even_scale = float(result["break_even_scale"])
    max_scale = max(1.25, break_even_scale * 1.35, 1.0 * 1.2)
    x_values = [0, max_scale * 0.25, max_scale * 0.5, max_scale * 0.75, max_scale]
    sales = [x * result["sales_net"] for x in x_values]
    total_costs = [result["fixed_operating_costs"] + x * result["operating_variable_costs"] for x in x_values]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x_values, y=sales, mode="lines", name="Ventas netas"))
    fig.add_trace(go.Scatter(x=x_values, y=total_costs, mode="lines", name="Costos operativos totales"))
    fig.add_vline(x=break_even_scale, line_dash="dash", annotation_text="Punto de equilibrio")
    fig.add_vline(x=1, line_dash="dot", annotation_text="Volumen previsto")
    fig.update_layout(
        xaxis_title="Escala de la mezcla prevista (1 = volumen cargado)",
        yaxis_title="Importe neto de IVA",
        hovermode="x unified",
        legend_title="",
        margin=dict(l=10, r=10, t=35, b=10),
    )
    return fig


def run_model(products: list[dict], variable_costs: list[dict], fixed_costs: list[dict], target_profit: float, period: str) -> dict:
    return calculate_business_model(
        products=products,
        variable_costs=variable_costs,
        fixed_costs=fixed_costs,
        target_operating_profit=target_profit,
        period=period,
    )



def stable_data_editor(name: str, default_df: pd.DataFrame, config_signature: tuple = (), **editor_kwargs) -> pd.DataFrame:
    """Muestra un st.data_editor sin perder lo que el usuario escribe.

    Cómo funciona st.data_editor: no guarda la tabla completa, sino la tabla que
    recibe (la "base") más una lista de cambios que hizo el usuario. Si en cada
    recarga le pasamos una base distinta, Streamlit descarta o duplica esos
    cambios y el valor recién escrito desaparece.

    Por eso:
    - La base solo cambia cuando cambia la configuración del editor (por ejemplo,
      las opciones del selector de producto). En ese caso guardamos la última
      versión editada como nueva base y usamos una clave nueva para el widget.
    - Mientras la configuración no cambie, la base queda fija y el widget
      acumula los cambios del usuario sin interferencias.
    """
    base_key = f"{name}_base"
    last_key = f"{name}_last"
    signature_key = f"{name}_signature"
    version_key = f"{name}_version"

    if base_key not in st.session_state:
        st.session_state[base_key] = default_df.reset_index(drop=True)
        st.session_state[version_key] = 0
        st.session_state[signature_key] = config_signature

    if st.session_state[signature_key] != config_signature:
        # Cambió la configuración: consolidamos lo editado antes de reiniciar el widget.
        if last_key in st.session_state:
            st.session_state[base_key] = st.session_state[last_key].copy().reset_index(drop=True)
        st.session_state[version_key] += 1
        st.session_state[signature_key] = config_signature

    edited = st.data_editor(
        st.session_state[base_key],
        key=f"{name}_widget_{st.session_state[version_key]}",
        **editor_kwargs,
    )
    st.session_state[last_key] = edited.copy()
    return edited


# -----------------------------------------------------------------------------
# Período
# -----------------------------------------------------------------------------
period_col, custom_col, target_col = st.columns([1, 1, 1])
with period_col:
    period_option = st.selectbox(
        "Período de análisis",
        ["Mensual", "Trimestral", "Semestral", "Anual", "Personalizado"],
        index=0,
        help="Las unidades previstas y los costos fijos deben corresponder al mismo período.",
    )
with custom_col:
    custom_period = st.text_input("Nombre del período", value="", placeholder="Ej.: campaña verano") if period_option == "Personalizado" else ""
    period_label = custom_period.strip() or "Personalizado" if period_option == "Personalizado" else period_option
with target_col:
    target_profit = st.number_input(
        "Utilidad operativa objetivo",
        min_value=0.0,
        value=0.0,
        step=100_000.0,
        help="Objetivo antes de costos financieros e impuestos. Se utiliza para estimar las ventas necesarias.",
    )

st.divider()

# -----------------------------------------------------------------------------
# A. Productos
# -----------------------------------------------------------------------------
st.subheader("1. Productos y ventas previstas")
st.caption(
    "Agregá una fila por producto. Si tu negocio vende uno solo, cargá una única fila. "
    "La mezcla de ventas se calcula automáticamente a partir de las unidades previstas."
)

product_defaults = pd.DataFrame(
    [
        {
            "Producto": "Silla ergonómica",
            "Precio ingresado": 82_979.0,
            "Precio incluye IVA": "No",
            "IVA de venta (%)": 21.0,
            "Unidades previstas": 500.0,
        },
        {
            "Producto": "Escritorio de oficina",
            "Precio ingresado": 165_000.0,
            "Precio incluye IVA": "No",
            "IVA de venta (%)": 21.0,
            "Unidades previstas": 150.0,
        },
    ]
)
products_df = stable_data_editor(
    "products",
    product_defaults,
    num_rows="dynamic",
    height="content",
    width="stretch",
    hide_index=True,
    column_config={
        "Producto": st.column_config.TextColumn("Producto", required=True, help="Nombre o descripción del producto."),
        "Precio ingresado": st.column_config.NumberColumn("Precio de venta", min_value=0.0, format="%.15g", help="Ingresá el precio de venta unitario."),
        "Precio incluye IVA": st.column_config.SelectboxColumn("Precio incluye IVA", options=["Sí", "No"], required=True),
        "IVA de venta (%)": st.column_config.SelectboxColumn("Alícuota IVA (%)", options=[0.0, 10.5, 21.0, 27.0], required=True, help="0 para operaciones exentas, no gravadas o si sos monotributista."),
        "Unidades previstas": st.column_config.NumberColumn("Cantidad vendida real o estimada", min_value=0.0, format="%.15g", help="Cantidad vendida en el período analizado."),
    },
)

products = products_from_frame(products_df)
product_names = [p["name"] for p in products] or ["Producto 1"]

st.caption("El motor convierte todos los precios a valores netos de IVA antes de calcular ventas y contribución marginal.")

# -----------------------------------------------------------------------------
# B. Costos variables
# -----------------------------------------------------------------------------
st.divider()
st.subheader("2. Costos variables")
st.caption(
    "Los conceptos son editables. Podés asignarlos a un producto o a todos. "
    "Los costos financieros variables quedan fuera de la contribución marginal operativa."
)
variable_columns = [
    "Concepto", "Producto", "Clasificación", "Función", "Base de cálculo", "Importe",
    "Importe incluye IVA", "Alícuota IVA (%)", "Comprobante", "Crédito fiscal IVA",
    "Deducible Ganancias",
]
# Ejemplo: fábrica de muebles. Importes netos de IVA, por unidad salvo indicación.
# Orden: Concepto, Producto, Clasificación, Función, Base de cálculo, Importe,
#        Importe incluye IVA, Alícuota IVA (%), Comprobante, Crédito fiscal IVA, Deducible Ganancias
variable_defaults = pd.DataFrame(
    [
        ["Materiales directos", "Silla ergonómica", "Operativo", "Producción", "Por unidad", 32_000.0, "No", 21.0, "Con factura", "Total", "Total"],
        ["Mano de obra directa (a destajo)", "Silla ergonómica", "Operativo", "Producción", "Por unidad", 6_000.0, "No", 0.0, "Con factura", "No", "Total"],
        ["Embalaje", "Silla ergonómica", "Operativo", "Producción", "Por unidad", 2_000.0, "No", 21.0, "Con factura", "Total", "Total"],
        ["Materiales directos", "Escritorio de oficina", "Operativo", "Producción", "Por unidad", 70_000.0, "No", 21.0, "Con factura", "Total", "Total"],
        ["Mano de obra directa (a destajo)", "Escritorio de oficina", "Operativo", "Producción", "Por unidad", 12_000.0, "No", 0.0, "Con factura", "No", "Total"],
        ["Embalaje", "Escritorio de oficina", "Operativo", "Producción", "Por unidad", 4_000.0, "No", 21.0, "Con factura", "Total", "Total"],
        ["Ingresos Brutos y tasa municipal", "Todos", "Operativo", "Comercialización", "% ventas netas", 6.0, "No", 0.0, "Con factura", "No", "Total"],
        ["Comisión del vendedor", "Todos", "Operativo", "Comercialización", "% ventas netas", 2.0, "No", 0.0, "Con factura", "No", "Total"],
        # Cobros: 50% tarjeta en 1 pago, 30% en 3 cuotas, 20% transferencia. El procesador cobra
        # sobre lo cobrado (con IVA): % neto = % del procesador × 1,21 × parte de ventas por ese medio.
        ["Arancel de cobro con tarjeta", "Todos", "Operativo", "Comercialización", "% ventas netas", 1.74, "No", 21.0, "Con factura", "Total", "Total"],
        ["Financiación de ventas en cuotas", "Todos", "Financiero", "Financiación", "% ventas netas", 1.52, "No", 21.0, "Con factura", "Total", "Total"],
    ],
    columns=variable_columns,
)
variable_df = stable_data_editor(
    "variable_costs",
    variable_defaults,
    # Si cambian los productos, cambian las opciones del selector: el ayudante
    # consolida los costos cargados antes de reconstruir la tabla.
    config_signature=tuple(product_names),
    num_rows="dynamic",
    height="content",
    width="stretch",
    hide_index=True,
    column_config={
        "Concepto": st.column_config.TextColumn("Concepto", required=False, help="Ej.: mercadería, materia prima, flete, comisión, Ingresos Brutos."),
        "Producto": st.column_config.SelectboxColumn("Producto", options=["Todos", *product_names], required=True),
        "Clasificación": st.column_config.SelectboxColumn("Clasificación", options=["Operativo", "Financiero"], required=True, help="Financiero se resta después del resultado operativo."),
        "Función": st.column_config.SelectboxColumn("Función", options=["Producción", "Aprovisionamiento", "Comercialización", "Administración", "Financiación", "Otros"], required=True),
        "Base de cálculo": st.column_config.SelectboxColumn("Base de cálculo", options=["Por unidad", "% ventas netas"], required=True),
        "Importe": st.column_config.NumberColumn("Importe", min_value=0.0, format="%.15g", help="Importe por unidad o porcentaje sobre ventas netas, según la base elegida."),
        "Importe incluye IVA": st.column_config.SelectboxColumn("Importe incluye IVA", options=["Sí", "No"], required=True),
        "Alícuota IVA (%)": st.column_config.SelectboxColumn("Alícuota IVA (%)", options=[0.0, 10.5, 21.0, 27.0], required=True, help="Alícuota del comprobante. Usá 0 para sueldos, impuestos y gastos sin IVA."),
        "Comprobante": st.column_config.SelectboxColumn("Comprobante", options=["Con factura", "Sin factura"], required=True, help="Con factura: el gasto tiene comprobante (factura, recibo de sueldo, boleta de impuesto). Sin factura: el gasto existe pero no está documentado; se toma el importe total pagado como costo, sin separar IVA ni computar crédito fiscal, y no debería marcarse como deducible en Ganancias."),
        "Crédito fiscal IVA": st.column_config.SelectboxColumn(
            "Crédito fiscal IVA", options=["No", "Total", "Parcial"], required=True,
            help="No: no computás crédito. Total: computás el 100% del IVA facturado. Parcial: aparece un campo para indicar qué porcentaje del IVA computás.",
        ),
        "Deducible Ganancias": st.column_config.SelectboxColumn(
            "Deducible Ganancias", options=["No", "Total", "Parcial"], required=True,
            help="No: no considerás deducible el gasto. Total: considerás deducible el 100% del costo económico. Parcial: aparece un campo para indicar qué proporción del costo es deducible, no la tasa de Ganancias.",
        ),
    },
)

variable_vat_percentages, variable_income_tax_percentages = render_partial_percentage_inputs(
    variable_df,
    section_key="variable",
    identity_columns=["Concepto", "Producto", "Clasificación", "Función", "Base de cálculo"],
)
variable_costs = variable_costs_from_frame(
    variable_df,
    vat_credit_percentages=variable_vat_percentages,
    income_tax_percentages=variable_income_tax_percentages,
)

# -----------------------------------------------------------------------------
# C. Costos fijos comunes
# -----------------------------------------------------------------------------
st.divider()
st.subheader("3. Costos fijos comunes de la empresa")
st.caption(
    "Se cargan una sola vez para toda la empresa y deben corresponder al período seleccionado. "
    "Los conceptos clasificados como Financiero se separan del resultado operativo."
)
fixed_columns = [
    "Concepto", "Clasificación", "Función", "Importe del período", "Importe incluye IVA", "Alícuota IVA (%)",
    "Comprobante", "Crédito fiscal IVA", "Deducible Ganancias",
]
# Ejemplo: fábrica de muebles. Importes mensuales netos de IVA.
# Orden: Concepto, Clasificación, Función, Importe del período, Importe incluye IVA,
#        Alícuota IVA (%), Comprobante, Crédito fiscal IVA, Deducible Ganancias
# Los sueldos se cargan como costo laboral total (bruto + contribuciones + ART + SAC y vacaciones).
fixed_defaults = pd.DataFrame(
    [
        ["Alquiler de la fábrica", "Operativo", "Producción", 1_500_000.0, "No", 21.0, "Con factura", "Total", "Total"],
        ["Energía eléctrica industrial", "Operativo", "Producción", 600_000.0, "No", 27.0, "Con factura", "Total", "Total"],
        ["Mantenimiento de máquinas", "Operativo", "Producción", 400_000.0, "No", 21.0, "Con factura", "Total", "Total"],
        ["Sueldos de planta y control de calidad", "Operativo", "Producción", 1_500_000.0, "No", 0.0, "Con factura", "No", "Total"],
        ["Sueldos de administración y gerencia", "Operativo", "Administración", 2_000_000.0, "No", 0.0, "Con factura", "No", "Total"],
        ["Software, seguros y estudio contable", "Operativo", "Administración", 1_000_000.0, "No", 21.0, "Con factura", "Total", "Total"],
        ["Intereses préstamo de maquinaria", "Financiero", "Financiación", 500_000.0, "No", 10.5, "Con factura", "Total", "Total"],
    ],
    columns=fixed_columns,
)
fixed_df = stable_data_editor(
    "fixed_costs",
    fixed_defaults,
    num_rows="dynamic",
    height="content",
    width="stretch",
    hide_index=True,
    column_config={
        "Concepto": st.column_config.TextColumn("Concepto", required=False, help="Ej.: alquiler, sueldos, seguros, servicios, honorarios."),
        "Clasificación": st.column_config.SelectboxColumn("Clasificación", options=["Operativo", "Financiero"], required=True, help="Financiero se resta después del resultado operativo."),
        "Función": st.column_config.SelectboxColumn("Función", options=["Producción", "Aprovisionamiento", "Comercialización", "Administración", "Financiación", "Otros"], required=True),
        "Importe del período": st.column_config.NumberColumn("Importe del período", min_value=0.0, format="%.15g"),
        "Importe incluye IVA": st.column_config.SelectboxColumn("Importe incluye IVA", options=["Sí", "No"], required=True),
        "Alícuota IVA (%)": st.column_config.SelectboxColumn("Alícuota IVA (%)", options=[0.0, 10.5, 21.0, 27.0], required=True, help="Alícuota del comprobante. Usá 0 para sueldos, impuestos y gastos sin IVA."),
        "Comprobante": st.column_config.SelectboxColumn("Comprobante", options=["Con factura", "Sin factura"], required=True, help="Con factura: el gasto tiene comprobante (factura, recibo de sueldo, boleta de impuesto). Sin factura: el gasto existe pero no está documentado; se toma el importe total pagado como costo, sin separar IVA ni computar crédito fiscal, y no debería marcarse como deducible en Ganancias."),
        "Crédito fiscal IVA": st.column_config.SelectboxColumn(
            "Crédito fiscal IVA", options=["No", "Total", "Parcial"], required=True,
            help="No: no computás crédito. Total: computás el 100% del IVA facturado. Parcial: aparece un campo para indicar qué porcentaje del IVA computás.",
        ),
        "Deducible Ganancias": st.column_config.SelectboxColumn(
            "Deducible Ganancias", options=["No", "Total", "Parcial"], required=True,
            help="No: no considerás deducible el gasto. Total: considerás deducible el 100% del costo económico. Parcial: aparece un campo para indicar qué proporción del costo es deducible, no la tasa de Ganancias.",
        ),
    },
)

fixed_vat_percentages, fixed_income_tax_percentages = render_partial_percentage_inputs(
    fixed_df,
    section_key="fixed",
    identity_columns=["Concepto", "Función"],
)
fixed_costs = fixed_costs_from_frame(
    fixed_df,
    vat_credit_percentages=fixed_vat_percentages,
    income_tax_percentages=fixed_income_tax_percentages,
)

no_invoice_credit_selected = any(
    cost.get("invoice") == "Sin factura" and cost.get("vat_credit_mode") != "No"
    for cost in [*variable_costs, *fixed_costs]
)
if no_invoice_credit_selected:
    st.warning(
        "Hay conceptos marcados sin factura pero con crédito fiscal seleccionado. "
        "El motor no reconocerá crédito fiscal de IVA para esos conceptos hasta que se indique un comprobante."
    )

with st.expander("Ayuda: cómo cargar los conceptos"):
    st.markdown(
        """
        - **Por unidad:** el importe se multiplica por las unidades previstas del producto.
        - **% ventas netas:** el porcentaje se aplica sobre las ventas netas de IVA del producto.
        - **Todos:** el concepto se aplica a cada producto; también podés asignarlo a uno específico.
        - **Importe incluye IVA:** indicá si el importe ingresado ya contiene el impuesto.
        - **Crédito fiscal IVA:** elegí No, Total o Parcial. Solo cuando elegís Parcial aparece un campo adicional para indicar qué proporción del IVA facturado podés computar.
        - **Ejemplo de IVA:** si el gasto tiene una alícuota del 21% y podés computar la mitad, ingresá **50%** en la proporción. No ingreses 10,5%; la aplicación calcula el 50% del IVA determinado al 21%.
        - **Deducible Ganancias:** elegí No, Total o Parcial. Si es Parcial, el campo adicional pide qué porcentaje del costo económico considerás deducible; no pide la tasa del impuesto a las Ganancias.
        - **Sin factura:** el modelo no reconoce crédito fiscal de IVA y trata el importe como desembolso total. Por eso no aparece el campo de proporción de IVA aunque se haya seleccionado Parcial.
        """
    )

# -----------------------------------------------------------------------------
# Cálculo y resultados
# -----------------------------------------------------------------------------
st.divider()
st.subheader("4. Resultados")

try:
    result = run_model(products, variable_costs, fixed_costs, target_profit, period_label)
except (ValueError, TypeError) as error:
    st.error(str(error))
    st.info("Revisá los datos cargados. Podés agregar, modificar o eliminar filas en las tablas anteriores.")
    st.stop()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Ventas netas de IVA", money(result["sales_net"]))
k2.metric("Contribución marginal", money(result["contribution_total"]))
k3.metric("Margen de contribución", percent(result["contribution_ratio"]))
k4.metric("Punto de equilibrio", money(result["break_even_sales_net"]))
k5.metric("Margen de seguridad", percent(result["safety_ratio"]))

r1, r2, r3 = st.columns(3)
r1.metric("Resultado operativo", money(result["operating_profit"]))
r2.metric("Costos financieros", money(result["financial_cost_total"]))
r3.metric("Resultado después de financiación", money(result["result_after_financing"]))

if result["break_even_scale"] is None:
    st.warning(
        "Con la mezcla prevista, la contribución marginal total no es positiva. "
        "No se puede calcular un punto de equilibrio operativo con estos supuestos. Revisá precios, costos y mezcla."
    )
else:
    st.caption(
        f"El punto de equilibrio se calcula manteniendo constante la mezcla de productos prevista para el período {period_label.lower()}. "
        "Los importes de ventas y equilibrio se expresan netos de IVA."
    )

st.markdown("**Resultado por producto**")
product_table = pd.DataFrame(
    [
        {
            "Producto": p["name"],
            "Cantidad vendida": formatted_number(p["planned_units"]),
            "Precio neto unitario": money(p["net_price"]),
            "Ventas netas": money(p["sales_net"]),
            "IVA débito": money(p["sales_vat_debit"]),
            "Costos variables operativos": money(p["operating_variable_costs"]),
            "Contribución marginal": money(p["contribution_total"]),
            "CM unitaria": money(p["contribution_unit"]),
        }
        for p in result["products"]
    ]
)
st.dataframe(product_table, hide_index=True, width="stretch")

if result["break_even_product_units"]:
    st.markdown("**Composición estimada del punto de equilibrio**")
    be_table = pd.DataFrame(
        [
            {
                "Producto": p["name"],
                "Cantidad vendida": formatted_number(p["planned_units"]),
                "Unidades en el punto de equilibrio": formatted_number(result["break_even_product_units"][p["name"]]),
                "Unidades para utilidad objetivo": formatted_number(result["target_product_units"][p["name"]]),
            }
            for p in result["products"]
        ]
    )
    st.dataframe(be_table, hide_index=True, width="stretch")
    if result["target_sales_net"] is not None:
        st.write(f"Ventas netas estimadas para alcanzar la utilidad operativa objetivo: **{money(result['target_sales_net'])}**")

fixed_table = pd.DataFrame(result["fixed_cost_breakdown"])
if not fixed_table.empty:
    for column in ["Costo económico", "Crédito fiscal IVA", "Potencialmente deducible"]:
        if column in fixed_table.columns:
            fixed_table[column] = fixed_table[column].map(money)
    with st.expander("Ver composición de costos fijos"):
        st.dataframe(fixed_table, hide_index=True, width="stretch")

chart = make_break_even_chart(result)
if chart is not None:
    st.plotly_chart(chart, width="stretch")

# -----------------------------------------------------------------------------
# IVA y clasificación de Ganancias
# -----------------------------------------------------------------------------
st.divider()
st.subheader("5. Información impositiva estimada")
st.caption(
    "Esta sección separa el IVA de los resultados económicos. No equivale a una declaración ni a una liquidación de impuestos."
)
i1, i2, i3, i4, i5 = st.columns(5)
i1.metric("Ventas facturadas", money(result["sales_gross"]))
i2.metric("IVA débito de ventas", money(result["sales_vat_debit"]))
i3.metric("Crédito fiscal computable", money(result["vat_creditable_total"]))
i4.metric("Diferencia débito - crédito", money(result["vat_estimated_difference"]))
i5.metric("Gastos marcados deducibles", money(result["income_tax_deductible_total"]))
st.caption(
    "La diferencia de IVA no contempla saldos a favor anteriores, retenciones, percepciones, pagos a cuenta ni ajustes. "
    "El importe marcado como deducible en Ganancias refleja únicamente las opciones cargadas por el usuario; no determina la deducción fiscal definitiva."
)

with st.expander("Ver detalle de costos variables"):
    variable_detail = pd.DataFrame(result["variable_cost_breakdown"])
    if variable_detail.empty:
        st.write("No se cargaron costos variables.")
    else:
        for column in ["Costo económico", "Crédito fiscal IVA", "Potencialmente deducible"]:
            variable_detail[column] = variable_detail[column].map(money)
        st.dataframe(variable_detail, hide_index=True, width="stretch")

# -----------------------------------------------------------------------------
# Escenarios
# -----------------------------------------------------------------------------
st.divider()
st.subheader("6. Simulación de escenarios")
st.caption("Las variaciones se aplican de manera general a todos los productos o conceptos de la categoría seleccionada.")
s1, s2, s3, s4 = st.columns(4)
with s1:
    price_delta = st.slider("Variación de precios", -30, 30, 0, 1, format="%d%%")
with s2:
    variable_delta = st.slider("Variación de costos variables", -30, 30, 0, 1, format="%d%%")
with s3:
    fixed_delta = st.slider("Variación de costos fijos", -30, 30, 0, 1, format="%d%%")
with s4:
    volume_delta = st.slider("Variación de volumen", -50, 100, 0, 1, format="%d%%")


def scenario_result(p_delta: int = 0, v_delta: int = 0, f_delta: int = 0, q_delta: int = 0) -> dict:
    scenario_products = deepcopy(products)
    scenario_variables = deepcopy(variable_costs)
    scenario_fixed = deepcopy(fixed_costs)
    for product in scenario_products:
        product["price"] *= 1 + p_delta / 100
        product["planned_units"] *= 1 + q_delta / 100
    for cost in scenario_variables:
        cost["amount"] *= 1 + v_delta / 100
    for cost in scenario_fixed:
        cost["amount"] *= 1 + f_delta / 100
    return run_model(scenario_products, scenario_variables, scenario_fixed, target_profit, period_label)

try:
    scenario = scenario_result(price_delta, variable_delta, fixed_delta, volume_delta)
    s5, s6, s7 = st.columns(3)
    s5.metric("Resultado después de financiación", money(scenario["result_after_financing"]), delta=money(scenario["result_after_financing"] - result["result_after_financing"]))
    s6.metric("Punto de equilibrio", money(scenario["break_even_sales_net"]))
    s7.metric("Margen de seguridad", percent(scenario["safety_ratio"]))
except (ValueError, TypeError) as error:
    st.error(f"El escenario no es válido con estas variaciones: {error}")

with st.expander("Análisis de sensibilidad: variación individual de ±10%"):
    sensitivity_cases = [
        ("Precios", -10, 0, 0, 0), ("Precios", 10, 0, 0, 0),
        ("Costos variables", 0, -10, 0, 0), ("Costos variables", 0, 10, 0, 0),
        ("Costos fijos", 0, 0, -10, 0), ("Costos fijos", 0, 0, 10, 0),
        ("Volumen", 0, 0, 0, -10), ("Volumen", 0, 0, 0, 10),
    ]
    sensitivity_rows = []
    for label, p_delta, v_delta, f_delta, q_delta in sensitivity_cases:
        try:
            case = scenario_result(p_delta, v_delta, f_delta, q_delta)
            sensitivity_rows.append(
                {
                    "Variable": label,
                    "Cambio": f"{p_delta or v_delta or f_delta or q_delta:+d}%",
                    "Resultado después de financiación": money(case["result_after_financing"]),
                    "Variación vs. base": money(case["result_after_financing"] - result["result_after_financing"]),
                }
            )
        except (ValueError, TypeError):
            sensitivity_rows.append(
                {"Variable": label, "Cambio": f"{p_delta or v_delta or f_delta or q_delta:+d}%", "Resultado después de financiación": "No calculable", "Variación vs. base": "—"}
            )
    st.dataframe(pd.DataFrame(sensitivity_rows), hide_index=True, width="stretch")

st.caption("Versión 0.2.3 · Modelo multiproducto · IVA estimado · Revisar clasificación y supuestos antes de utilizar datos reales.")
