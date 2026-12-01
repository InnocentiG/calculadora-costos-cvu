import unittest

from costos.core import calculate_business_model


class TestBusinessModel(unittest.TestCase):
    def setUp(self):
        self.product = {
            "name": "Producto A",
            "price": 121.0,
            "price_includes_vat": True,
            "sales_vat_rate": 21.0,
            "planned_units": 10.0,
        }

    def test_single_product_uses_same_multi_product_model(self):
        result = calculate_business_model(products=[self.product])
        self.assertAlmostEqual(result["sales_net"], 1000.0)
        self.assertAlmostEqual(result["sales_gross"], 1210.0)
        self.assertAlmostEqual(result["sales_vat_debit"], 210.0)
        self.assertAlmostEqual(result["contribution_total"], 1000.0)
        self.assertAlmostEqual(result["contribution_ratio"], 1.0)
        self.assertAlmostEqual(result["break_even_sales_net"], 0.0)

    def test_price_entered_without_vat(self):
        product = {**self.product, "price": 100.0, "price_includes_vat": False}
        result = calculate_business_model(products=[product])
        self.assertAlmostEqual(result["sales_net"], 1000.0)
        self.assertAlmostEqual(result["sales_gross"], 1210.0)
        self.assertAlmostEqual(result["sales_vat_debit"], 210.0)

    def test_variable_cost_with_full_vat_credit(self):
        cost = {
            "name": "Materia prima",
            "product": "Todos",
            "classification": "Operativo",
            "function": "Producción",
            "basis": "Por unidad",
            "amount": 121.0,
            "amount_includes_vat": True,
            "vat_rate": 21.0,
            "invoice": "Con factura",
            "vat_credit_mode": "Total",
            "income_tax_mode": "Total",
        }
        result = calculate_business_model(products=[self.product], variable_costs=[cost])
        # 121 por unidad incluye 21 de IVA: costo económico neto = 100 por unidad.
        self.assertAlmostEqual(result["operating_variable_costs"], 1000.0)
        self.assertAlmostEqual(result["variable_vat_creditable"], 210.0)
        self.assertAlmostEqual(result["contribution_total"], 0.0)
        self.assertAlmostEqual(result["income_tax_deductible_total"], 1000.0)

    def test_non_creditable_vat_remains_in_economic_cost(self):
        cost = {
            "name": "Gasto sin crédito",
            "product": "Todos",
            "classification": "Operativo",
            "basis": "Por unidad",
            "amount": 121.0,
            "amount_includes_vat": True,
            "vat_rate": 21.0,
            "invoice": "Con factura",
            "vat_credit_mode": "No",
        }
        result = calculate_business_model(products=[self.product], variable_costs=[cost])
        self.assertAlmostEqual(result["operating_variable_costs"], 1210.0)
        self.assertAlmostEqual(result["variable_vat_creditable"], 0.0)

    def test_no_invoice_means_no_input_vat_credit(self):
        cost = {
            "name": "Gasto sin comprobante",
            "product": "Todos",
            "classification": "Operativo",
            "basis": "Por unidad",
            "amount": 100.0,
            "amount_includes_vat": True,
            "vat_rate": 21.0,
            "invoice": "Sin factura",
            "vat_credit_mode": "Total",
        }
        result = calculate_business_model(products=[self.product], variable_costs=[cost])
        self.assertAlmostEqual(result["operating_variable_costs"], 1000.0)
        self.assertAlmostEqual(result["variable_vat_creditable"], 0.0)

    def test_percentage_cost_is_based_on_net_sales(self):
        cost = {
            "name": "Comisión",
            "product": "Todos",
            "classification": "Operativo",
            "basis": "% ventas netas",
            "amount": 5.0,
            "amount_includes_vat": False,
            "vat_rate": 0.0,
            "invoice": "Con factura",
            "vat_credit_mode": "No",
        }
        result = calculate_business_model(products=[self.product], variable_costs=[cost])
        self.assertAlmostEqual(result["operating_variable_costs"], 50.0)
        self.assertAlmostEqual(result["contribution_total"], 950.0)

    def test_financial_variable_cost_is_after_operating_result(self):
        cost = {
            "name": "Costo de financiación",
            "product": "Todos",
            "classification": "Financiero",
            "function": "Financiación",
            "basis": "% ventas netas",
            "amount": 2.0,
            "amount_includes_vat": False,
            "vat_rate": 0.0,
            "invoice": "Con factura",
            "vat_credit_mode": "No",
        }
        fixed = [{"name": "Alquiler", "function": "Administración", "amount": 100.0}]
        result = calculate_business_model(products=[self.product], variable_costs=[cost], fixed_costs=fixed)
        self.assertAlmostEqual(result["contribution_total"], 1000.0)
        self.assertAlmostEqual(result["operating_profit"], 900.0)
        self.assertAlmostEqual(result["financial_variable_costs"], 20.0)
        self.assertAlmostEqual(result["result_after_financing"], 880.0)

    def test_fixed_cost_vat_credit(self):
        fixed = [{
            "name": "Alquiler oficina",
            "function": "Administración",
            "amount": 121.0,
            "amount_includes_vat": True,
            "vat_rate": 21.0,
            "invoice": "Con factura",
            "vat_credit_mode": "Total",
            "income_tax_mode": "Total",
        }]
        result = calculate_business_model(products=[self.product], fixed_costs=fixed)
        self.assertAlmostEqual(result["fixed_operating_costs"], 100.0)
        self.assertAlmostEqual(result["fixed_vat_creditable"], 21.0)
        self.assertAlmostEqual(result["income_tax_deductible_total"], 100.0)

    def test_fixed_financing_cost_is_separated(self):
        fixed = [{"name": "Intereses", "function": "Financiación", "amount": 100.0}]
        result = calculate_business_model(products=[self.product], fixed_costs=fixed)
        self.assertAlmostEqual(result["fixed_operating_costs"], 0.0)
        self.assertAlmostEqual(result["fixed_financial_costs"], 100.0)
        self.assertAlmostEqual(result["operating_profit"], 1000.0)
        self.assertAlmostEqual(result["result_after_financing"], 900.0)

    def test_multi_product_mix_uses_forecast_quantities(self):
        product_b = {
            "name": "Producto B",
            "price": 242.0,
            "price_includes_vat": True,
            "sales_vat_rate": 21.0,
            "planned_units": 5.0,
        }
        fixed = [{"name": "Alquiler", "function": "Administración", "amount": 300.0}]
        result = calculate_business_model(products=[self.product, product_b], fixed_costs=fixed)
        self.assertAlmostEqual(result["sales_net"], 2000.0)
        # Contribución prevista = 1.000 + 1.000 = 2.000; CF = 300; factor PE = 0,15.
        self.assertAlmostEqual(result["break_even_scale"], 0.15)
        self.assertAlmostEqual(result["break_even_sales_net"], 300.0)
        self.assertAlmostEqual(result["break_even_product_units"]["Producto A"], 1.5)
        self.assertAlmostEqual(result["break_even_product_units"]["Producto B"], 0.75)

    def test_partial_iva_credit_and_income_tax_deduction(self):
        cost = {
            "name": "Servicio",
            "product": "Todos",
            "classification": "Operativo",
            "basis": "Por unidad",
            "amount": 121.0,
            "amount_includes_vat": True,
            "vat_rate": 21.0,
            "invoice": "Con factura",
            "vat_credit_mode": "Parcial",
            "vat_credit_pct": 50.0,
            "income_tax_mode": "Parcial",
            "income_tax_pct": 25.0,
        }
        result = calculate_business_model(products=[self.product], variable_costs=[cost])
        self.assertAlmostEqual(result["operating_variable_costs"], 1105.0)
        self.assertAlmostEqual(result["variable_vat_creditable"], 105.0)
        self.assertAlmostEqual(result["income_tax_deductible_total"], 276.25)

    def test_rejects_duplicate_product_names(self):
        with self.assertRaises(ValueError):
            calculate_business_model(products=[self.product, self.product])

    def test_rejects_missing_product(self):
        with self.assertRaises(ValueError):
            calculate_business_model(products=[])

    def test_fixed_classification_financial(self):
        fixed = [{"name": "Intereses", "classification": "Financiero", "function": "Administración", "amount": 100.0}]
        result = calculate_business_model(products=[self.product], fixed_costs=fixed)
        self.assertAlmostEqual(result["fixed_financial_costs"], 100.0)
        self.assertAlmostEqual(result["operating_profit"], 1000.0)
        self.assertEqual(result["fixed_cost_breakdown"][0]["Clasificación"], "Financiero")

    def test_fixed_classification_overrides_function(self):
        fixed = [{"name": "Sueldo tesorería", "classification": "Operativo", "function": "Financiación", "amount": 100.0}]
        result = calculate_business_model(products=[self.product], fixed_costs=fixed)
        self.assertAlmostEqual(result["fixed_operating_costs"], 100.0)
        self.assertAlmostEqual(result["operating_profit"], 900.0)

    def test_variable_classification_overrides_function(self):
        cost = {"name": "Gasto", "classification": "Operativo", "function": "Financiación", "amount": 10.0}
        result = calculate_business_model(products=[self.product], variable_costs=[cost])
        self.assertAlmostEqual(result["operating_variable_costs"], 100.0)
        self.assertAlmostEqual(result["financial_variable_costs"], 0.0)

        
if __name__ == "__main__":
    unittest.main()
