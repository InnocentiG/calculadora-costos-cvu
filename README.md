# Calculadora de costos — análisis CVU

Aplicación web desarrollada con Python y Streamlit para analizar costos, contribución marginal, punto de equilibrio, margen de seguridad, resultado operativo y resultado después de financiación.

**👉 Probala online: [calculadora-costos.streamlit.app](https://calculadora-costos.streamlit.app/)**. No hace falta instalar nada: abre con un ejemplo cargado que se puede modificar.

![Resultados del ejemplo precargado: indicadores, resultado por producto, punto de equilibrio y gráfico](docs/captura.png)

## Versión 0.3.0

La aplicación utiliza un único modelo **multiproducto**. Para analizar un negocio de un solo producto, se carga una sola fila en la tabla de productos.

Al abrirla, la aplicación muestra un **ejemplo precargado**: una fábrica de muebles que produce sillas ergonómicas y escritorios de oficina. Todos los datos son editables, y para analizar otro negocio basta con reemplazarlos.

### Funcionalidades

- Alta, edición y eliminación de productos.
- Precio de venta por producto ingresado con IVA o sin IVA, con alícuota configurable.
- Volumen previsto por producto y período mensual por defecto (trimestral, semestral, anual o personalizado).
- Costos variables con conceptos editables y asignación a un producto o a todos.
- Costos variables expresados por unidad o como porcentaje de las ventas netas.
- Separación de costos variables operativos y financieros.
- Costos fijos comunes a la empresa, clasificados como operativos o financieros y agrupados por función.
- Tratamiento de cada concepto: importe con/sin IVA, comprobante, crédito fiscal total/parcial/no computable y clasificación de deducibilidad en Ganancias. Los porcentajes adicionales solo aparecen cuando se selecciona «Parcial».
- Cálculo del costo económico incorporando el IVA no computable.
- Contribución marginal operativa, punto de equilibrio con mezcla de ventas prevista, margen de seguridad y utilidad operativa objetivo.
- Resultado después de financiación.
- Estimación informativa del IVA débito, crédito fiscal computable y diferencia entre ambos.
- Simulación de escenarios y análisis de sensibilidad.
- Pruebas automáticas del motor de cálculo.

## Requisitos

- Python 3.11 o superior.
- Visual Studio Code (recomendado).
- Git (para control de versiones y publicación).

## Ejecutar localmente en Windows (PowerShell)

1. Abrí esta carpeta en Visual Studio Code.
2. Abrí la terminal integrada.
3. Creá un entorno virtual:

   ```powershell
   py -m venv .venv
   ```

4. Activá el entorno:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

   Si PowerShell bloquea la activación, podés habilitarla solo para la terminal actual:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\.venv\Scripts\Activate.ps1
   ```

5. Instalá las dependencias:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

6. Iniciá la aplicación:

   ```powershell
   streamlit run app.py
   ```

Streamlit abrirá la aplicación en el navegador local.

## Ejecutar las pruebas

Desde la carpeta raíz del proyecto:

```powershell
python -m unittest tests.test_core -v
```

## Estructura

```text
calculadora-costos/
├── app.py
├── costos/
│   ├── __init__.py
│   └── core.py
├── tests/
│   └── test_core.py
├── docs/
│   └── modelo_de_calculo.md
├── .streamlit/
│   └── config.toml
├── .gitignore
├── README.md
├── VERSION
└── requirements.txt
```

## Criterio metodológico y límites

Consultar `docs/modelo_de_calculo.md` para conocer las fórmulas, los supuestos y las limitaciones del modelo.

> La aplicación es una herramienta de análisis gerencial y aprendizaje. La clasificación de costos y el tratamiento fiscal deben validarse para cada contribuyente y operación. La aplicación no reemplaza un sistema contable ni una liquidación profesional de impuestos.


### Ajustes de la versión 0.2.2

- Los importes y cantidades se muestran sin decimales cuando estos son ceros.
- Los porcentajes de crédito fiscal y deducibilidad ya no ocupan columnas permanentes en las tablas. Los campos aparecen únicamente para los conceptos marcados como «Parcial».
- Para IVA parcial se ingresa la proporción del IVA facturado que se computa. Ejemplo: alícuota del 21% y crédito fiscal computable del 50%: ingresar 50, no 10,5.
- Para Ganancias parcial se ingresa la proporción del costo económico que se considera deducible; no se ingresa la tasa del impuesto.


### Ajustes de la versión 0.2.3

- Se guardan explícitamente los datos devueltos por cada editor (productos, costos variables y costos fijos) en el estado de la aplicación.
- Las celdas numéricas muestran hasta 15 cifras significativas y omiten los ceros decimales finales (por ejemplo, 100000 en lugar de 100000.00).
- Al agregar, quitar o renombrar productos, el cambio de opciones del selector de productos en costos variables ya no debería borrar los costos previamente cargados.
- Se conserva el modelo multiproducto y el tratamiento condicional de porcentajes parciales de IVA y Ganancias de la versión 0.2.2.

**Prueba manual recomendada:** cargar dos productos y tres costos variables; agregar un tercer producto; comprobar que los tres costos variables permanezcan. Repetir editando el nombre de un producto y agregando/eliminando filas.


### Ajustes de la versión 0.3.0

- Los costos fijos tienen una columna «Clasificación» (Operativo/Financiero). La clasificación define si el costo se resta antes o después del resultado operativo; la función solo agrupa.
- Se aplica la misma regla a los costos variables: un concepto clasificado como «Operativo» sigue siendo operativo aunque su función sea «Financiación».
- Ejemplo precargado de una fábrica de muebles con dos productos, costos variables por producto y sobre ventas, y costos fijos mensuales.
- Las tablas de carga muestran todas sus filas, sin barra de desplazamiento interna.
- Tema visual oscuro.
- Tres pruebas nuevas del motor (16 en total).
