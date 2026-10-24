import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from integracoes_financeiras import calcular_impostos,preparar_nfse
class Tests(unittest.TestCase):
 def test_tax(self):
  self.assertEqual(calcular_impostos(dict(base_servicos=100,base_pecas=50,aliquota_servicos=5,aliquota_pecas=10))['total_estimado'],10.0)
 def test_document(self):
  x=preparar_nfse(dict(numero_os='5',cnpj_prestador='12345678000199',documento_tomador='12345678901',codigo_servico='1',descricao_servico='A',valor_servico=15))
  self.assertFalse(x['emissao_realizada'])
 def test_invalid(self):
  with self.assertRaises(ValueError): preparar_nfse(dict(numero_os='5',cnpj_prestador='123',documento_tomador='123',codigo_servico='1',descricao_servico='A',valor_servico=15))
if __name__=='__main__':unittest.main()
