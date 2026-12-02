# Modelo de cálculo — versión 0.3.0

## 1. Alcance

La aplicación implementa un modelo multiproducto de costeo variable y análisis costo–volumen–utilidad (CVU). Un negocio de un solo producto se representa cargando un único producto; no hay un modo de cálculo uniproducto separado.

Los importes deben expresarse en una misma moneda y corresponder al período elegido. La aplicación permite seleccionar período mensual, trimestral, semestral, anual o personalizado. Los costos fijos y los volúmenes previstos deben utilizar ese mismo período.

## 2. Productos y precios

Cada producto contiene:

- Nombre.
- Precio ingresado.
- Indicador de si el precio ingresado incluye IVA.
- Alícuota de IVA sobre la venta.
- Unidades previstas para el período.

El precio se convierte a importe neto de IVA antes del análisis CVU.

Si el precio ingresado incluye IVA:

`Precio neto = Precio ingresado / (1 + alícuota de IVA)`

Si el precio ingresado no incluye IVA:

`Precio neto = Precio ingresado`

El IVA débito estimado por venta se calcula como la diferencia entre el importe bruto y el neto.

## 3. Costos variables

Los conceptos son configurables y pueden:

- Aplicarse a un producto específico o a todos los productos.
- Ser operativos o financieros, según la columna «Clasificación». La función del concepto no cambia la clasificación; solo se usa cuando la clasificación está vacía.
- Expresarse como importe por unidad o como porcentaje de las ventas netas.
- Tener un tratamiento propio de IVA y una clasificación separada de deducibilidad en Ganancias.

Para un costo expresado por unidad, el importe económico unitario se multiplica por las unidades previstas del producto.

Para un costo expresado como porcentaje, el importe se calcula sobre las ventas netas de IVA del producto al que se asigna el concepto.

Si un proveedor cobra un porcentaje sobre el importe total cobrado (por ejemplo, el arancel de una tarjeta o de un procesador de pagos, que se aplica sobre el precio con IVA) y solo una parte de las ventas se cobra por ese medio, el porcentaje equivalente sobre ventas netas es:

`% sobre ventas netas = % del proveedor × (1 + alícuota de IVA de venta) × proporción de ventas cobradas por ese medio`

Las retenciones y percepciones que practican los procesadores de pago (IVA, Ganancias, Ingresos Brutos) no son costos: son pagos a cuenta de esos impuestos.

### 3.1 Tratamiento del IVA en los costos

Cuando existe comprobante:

- Si el importe ingresado incluye IVA, se separan el importe neto y el IVA.
- Si el importe no incluye IVA, el impuesto se calcula sobre el importe ingresado.
- El crédito fiscal se determina según la opción elegida: no computable, total o parcial.
- El costo económico es el importe bruto menos el crédito fiscal computable.

`Costo económico = Importe neto + IVA - Crédito fiscal computable`

Cuando se indica que no hay factura/comprobante, el modelo interpreta el importe ingresado como desembolso total, no reconoce crédito fiscal y no desagrega IVA.

Para un crédito fiscal parcial, el usuario informa qué proporción del IVA facturado es computable (0 a 100%). Por ejemplo, si la alícuota es 21% y solo puede computarse la mitad del IVA, se ingresa 50%; el motor calcula automáticamente el 50% del IVA resultante. No se ingresa 10,5%, porque ese sería el porcentaje efectivo sobre el importe neto, no la proporción del IVA.

Para una deducibilidad parcial en Ganancias, el usuario informa qué proporción del costo económico considera deducible. No se ingresa la tasa del impuesto a las Ganancias.

## 4. Costos fijos

Los costos fijos son comunes a la empresa en esta versión y corresponden al período elegido. Cada concepto se clasifica como **operativo** o **financiero**, y además puede agruparse por función: producción, aprovisionamiento, comercialización, administración, financiación u otros.

El costo económico de cada concepto se obtiene aplicando las mismas reglas de IVA que para los costos variables.

Los costos fijos clasificados como financieros se muestran separadamente y se restan después del resultado operativo. Los costos fijos operativos se utilizan en el resultado operativo y en el punto de equilibrio. Si un concepto no tiene clasificación, se considera financiero cuando su función es «Financiación».

Los sueldos se cargan como costo laboral total del empleador (sueldo bruto, contribuciones patronales, ART y seguros, y SAC y vacaciones prorrateados), no como el importe neto que cobra el empleado.

## 5. Fórmulas del modelo multiproducto

Para cada producto `i`:

`Ventas netas_i = Precio neto_i × Unidades previstas_i`

`Contribución marginal_i = Ventas netas_i - Costos variables operativos_i`

En el conjunto de productos:

`Ventas netas totales = Σ Ventas netas_i`

`Contribución marginal total = Ventas netas totales - Costos variables operativos totales`

`Margen de contribución ponderado = Contribución marginal total / Ventas netas totales`

`Resultado operativo = Contribución marginal total - Costos fijos operativos`

`Costos financieros = Costos variables financieros + Costos fijos financieros`

`Resultado después de financiación = Resultado operativo - Costos financieros`

### 5.1 Mezcla y punto de equilibrio

La mezcla de ventas se deriva automáticamente de las unidades previstas cargadas para cada producto. Para calcular el punto de equilibrio, se supone que esas cantidades relativas se mantienen constantes: todos los productos aumentan o disminuyen en la misma proporción.

`Factor de escala de equilibrio = Costos fijos operativos / Contribución marginal prevista`

`Punto de equilibrio en ventas netas = Ventas netas previstas × Factor de escala de equilibrio`

`Unidades de equilibrio_i = Unidades previstas_i × Factor de escala de equilibrio`

El punto de equilibrio se calcula sobre la operación, antes de los costos financieros. Si la contribución marginal total prevista no es positiva, el modelo no informa un punto de equilibrio operativo.

### 5.2 Margen de seguridad

`Margen de seguridad en ventas = Ventas netas previstas - Ventas netas de equilibrio`

`Margen de seguridad % = Margen de seguridad en ventas / Ventas netas previstas`

### 5.3 Utilidad operativa objetivo

`Factor para objetivo = (Costos fijos operativos + Utilidad operativa objetivo) / Contribución marginal prevista`

Las unidades objetivo de cada producto y las ventas netas objetivo se calculan multiplicando sus valores previstos por ese factor. La utilidad objetivo se considera antes de financiación e impuestos.

## 6. Indicadores impositivos informativos

El IVA débito estimado corresponde al impuesto calculado sobre las ventas. El crédito fiscal estimado surge de los costos para los que el usuario indicó que existe comprobante y que el IVA es computable.

`Diferencia estimada = IVA débito - Crédito fiscal computable`

Esta diferencia no representa necesariamente el saldo a ingresar: no contempla saldos a favor anteriores, retenciones, percepciones, pagos a cuenta, ajustes ni otros tratamientos particulares.

La aplicación también suma los importes de gastos que el usuario clasificó como deducibles total o parcialmente en Ganancias. Ese indicador no es una determinación de la ganancia neta imponible ni calcula el impuesto. La deducibilidad real depende de la normativa, el tipo de operación, la documentación y las circunstancias del contribuyente.

## 7. Supuestos y limitaciones

- No se modelan inventarios ni diferencias entre unidades producidas y vendidas.
- Se supone linealidad de los costos variables dentro del rango relevante.
- Los costos fijos son comunes a la empresa; no se asignan costos fijos específicos a productos.
- Los porcentajes variables se aplican sobre ventas netas de IVA.
- La mezcla prevista se mantiene constante para el punto de equilibrio y el objetivo.
- Cada producto tiene una única alícuota de IVA de venta en el período.
- No se modelan descuentos, notas de crédito/débito, retenciones, percepciones, saldos previos de IVA ni regímenes especiales.
- No se determina la base imponible ni el impuesto a las Ganancias.
- No se calcula costeo absorbente, valuación de inventarios, capacidad ociosa ni costos fijos escalonados.
- No reemplaza un sistema contable, de facturación ni el asesoramiento profesional.

## 8. Ejemplo precargado

La aplicación abre con una fábrica de muebles ficticia que produce sillas ergonómicas y escritorios de oficina en un período mensual. Los importes se cargan netos de IVA, con su alícuota y crédito fiscal computable, como corresponde a un responsable inscripto.

Supuestos principales:

- La mano de obra directa se paga por pieza (a destajo) y por eso es un costo variable. Si los operarios cobraran un sueldo mensual, sería un costo fijo.
- Ingresos Brutos y tasa municipal, comisión del vendedor, arancel de cobro con tarjeta y financiación de ventas en cuotas se expresan como porcentaje de las ventas netas.
- La energía eléctrica tributa IVA al 27% y los intereses del préstamo bancario, al 10,5%; los intereses se clasifican como costo financiero.

El ejemplo es ilustrativo: los importes no representan precios ni costos de mercado.
