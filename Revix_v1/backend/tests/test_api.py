"""Isolated smoke tests. Run: python -m unittest discover -s backend/tests -v (from repository root)."""
import os,sys,tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient
class APITests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.directory=tempfile.TemporaryDirectory()
  os.environ['BG_DATA_DIR']=cls.directory.name
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
  from main import app
  cls.client=TestClient(app)
 def test_login_orders_finance_permissions(self):
  c=self.client
  self.assertFalse(c.get('/api/health').json()['initialized'])
  self.assertEqual(c.post('/api/setup',json={'username':'admin','name':'Admin','password':'AdminSenhaComplexa123!'}).status_code,200)
  t=c.post('/api/auth/login',json={'username':'admin','password':'AdminSenhaComplexa123!'}).json()['token']
  h={'Authorization':'Bearer '+t}
  self.assertEqual(c.get('/api/auth/me',headers=h).json()['role'],'administrador')
  order={'status':'ORÇAMENTO','cliente_nome':'Cliente Demo','pecas_lista':[{'descricao':'Peça','qtd':2,'valor_unitario':20}], 'servicos_lista':[{'descricao':'Serviço','qtd':1,'valor_unitario':50}]}
  r=c.post('/api/orders',headers=h,json=order)
  self.assertEqual(r.status_code,200,r.text)
  num=r.json()['numero']
  self.assertEqual(c.get('/api/orders',headers=h).json()[0]['total'],90)
  payment={'numero_os':num,'valor':10,'data':'19/10/2026','metodo':'PIX','chave':'demo-pix-1'}
  self.assertEqual(c.post('/api/finance/payments',headers=h,json=payment).status_code,422)
  current=c.get('/api/orders/'+num,headers=h).json()
  current['status']='APROVADO'
  self.assertEqual(c.put('/api/orders/'+num,headers=h,json=current).status_code,200)
  self.assertEqual(c.post('/api/finance/payments',headers=h,json=payment).status_code,200)
  self.assertEqual(c.get('/api/finance/summary',headers=h).json()['summary']['recebido_os'],10)
  self.assertEqual(c.get('/api/users',headers=h).status_code,200)
  self.assertEqual(c.get('/api/orders').status_code,401)
