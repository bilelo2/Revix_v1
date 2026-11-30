"""Isolated smoke tests. Run: python -m unittest discover -s backend/tests -v (from repository root)."""
import atexit,os,sys,tempfile,unittest
from pathlib import Path
from fastapi.testclient import TestClient

def _restore_env(valor):
   if valor is None:
    os.environ.pop('BG_DATA_DIR', None)
   else:
    os.environ['BG_DATA_DIR'] = valor

# test_vehicle_catalog importa main durante o discovery, antes de qualquer
# setUpClass. Este módulo é o primeiro carregado, então fixe BG_DATA_DIR aqui
# para que o módulo main em cache nunca aponte para backend/legacy/dados.
_OLD_BG_DATA_DIR = os.environ.get('BG_DATA_DIR')
_TEST_DATA_DIR = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ['BG_DATA_DIR'] = _TEST_DATA_DIR.name
atexit.register(_restore_env, _OLD_BG_DATA_DIR)

class APITests(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
   cls.directory=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
   cls.old_bg_data_dir=os.environ.get('BG_DATA_DIR')
   os.environ['BG_DATA_DIR']=cls.directory.name
   sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
   from main import app
   cls.client=TestClient(app)
  @classmethod
  def tearDownClass(cls):
   # Restaura apenas o ambiente: o main em cache ainda usa este diretório.
   _restore_env(cls.old_bg_data_dir)
  def test_login_orders_finance_permissions(self):
   c=self.client
   self.assertFalse(c.get('/api/health').json()['initialized'])
   self.assertEqual(c.post('/api/setup',json={'tenant':{'slug':'revix','nome':'Revix'},'admin':{'username':'admin','name':'Admin','password':'AdminSenhaComplexa123!'}}).status_code,200)
   t=c.post('/api/auth/login',json={'tenant':'revix','username':'admin','password':'AdminSenhaComplexa123!'}).json()['token']
   h={'Authorization':'Bearer '+t}
   self.assertEqual(c.get('/api/auth/me',headers=h).json()['role'],'administrador')
   order={'status':'ORÇAMENTO','cliente_nome':'Cliente Demo','pecas_lista':[{'descricao':'Peça','qtd':2,'valor_unitario':20}], 'servicos_lista':[{'descricao':'Serviço','qtd':1,'valor_unitario':50}]}
   r=c.post('/api/orders',headers=h,json=order)
   self.assertEqual(r.status_code,200,r.text)
   num=r.json()['numero']
   self.assertEqual(c.get('/api/orders',headers=h).json()['items'][0]['total'],90)
   payment={'numero_os':num,'valor':10,'data':'19/10/2026','metodo':'PIX','chave':'demo-pix-1'}
   self.assertEqual(c.post('/api/finance/payments',headers=h,json=payment).status_code,422)
   current=c.get('/api/orders/'+num,headers=h).json()
   current['status']='APROVADO'
   self.assertEqual(c.put('/api/orders/'+num,headers=h,json=current).status_code,200)
   self.assertEqual(c.post('/api/finance/payments',headers=h,json=payment).status_code,200)
   self.assertEqual(c.get('/api/finance/summary',headers=h).json()['summary']['recebido_os'],10)
   self.assertEqual(c.get('/api/users',headers=h).status_code,200)
   self.assertEqual(c.get('/api/orders').status_code,401)


class DiscountTests(unittest.TestCase):
  """Descontos da OS: reutiliza o módulo main já carregado (cache do BG_DATA_DIR)."""

  @classmethod
  def setUpClass(cls):
   sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
   cls.directory=None
   cls.old_bg_data_dir=os.environ.get('BG_DATA_DIR')
   if 'main' not in sys.modules:
    cls.directory=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    os.environ['BG_DATA_DIR']=cls.directory.name
   from main import app
   cls.client=TestClient(app)
   if not cls.client.get('/api/health').json()['initialized']:
    cls.client.post('/api/setup',json={'tenant':{'slug':'revix','nome':'Revix'},'admin':{'username':'admin','name':'Admin','password':'AdminSenhaComplexa123!'}})
   token=cls.client.post('/api/auth/login',json={'tenant':'revix','username':'admin','password':'AdminSenhaComplexa123!'}).json()['token']
   cls.headers={'Authorization':'Bearer '+token}

  @classmethod
  def tearDownClass(cls):
   if cls.directory is not None:
    _restore_env(cls.old_bg_data_dir)
    # Não apagar o diretório: o main em cache pode ser reutilizado depois.

  def _criar_os(self, tipo='percentual', valor=10):
   order={'status':'ORÇAMENTO','cliente_nome':'Cliente Desconto',
          'pecas_lista':[{'descricao':'Peça 100','qtd':1,'valor_unitario':100}],
          'desconto_tipo':tipo,'desconto_valor':valor}
   r=self.client.post('/api/orders',headers=self.headers,json=order)
   self.assertEqual(r.status_code,200,r.text)
   return r.json()

  def test_desconto_percentual_post_e_get(self):
   criado=self._criar_os('percentual',10)
   self.assertEqual(criado['subtotal'],100)
   self.assertEqual(criado['desconto_aplicado'],10)
   self.assertEqual(criado['total'],90)
   self.assertEqual(criado['desconto_tipo'],'percentual')
   r=self.client.get('/api/orders/'+criado['numero'],headers=self.headers)
   self.assertEqual(r.status_code,200,r.text)
   self.assertEqual(r.json()['desconto_tipo'],'percentual')
   self.assertEqual(r.json()['desconto_aplicado'],10)
   self.assertEqual(r.json()['total'],90)

  def test_put_com_desconto_em_valor_recalcula_e_incrementa_versao(self):
   criado=self._criar_os('percentual',10)
   atual=self.client.get('/api/orders/'+criado['numero'],headers=self.headers).json()
   versao=atual['versao']
   atual['desconto_tipo']='valor'
   atual['desconto_valor']=25
   # O payload devolvido pelo GET contém campos calculados (subtotal, total,
   # desconto_aplicado): o frontend os reenvia e o modelo deve tolerá-los.
   r=self.client.put('/api/orders/'+criado['numero'],headers=self.headers,json=atual)
   self.assertEqual(r.status_code,200,r.text)
   salvo=r.json()
   self.assertEqual(salvo['desconto_tipo'],'valor')
   self.assertEqual(salvo['desconto_aplicado'],25)
   self.assertEqual(salvo['total'],75)
   self.assertEqual(salvo['versao'],versao+1)

  def test_desconto_tipo_invalido_e_maior_que_subtotal_devolvem_422(self):
   base={'status':'ORÇAMENTO','cliente_nome':'Cliente Inválido',
         'pecas_lista':[{'descricao':'Peça 100','qtd':1,'valor_unitario':100}]}
   r=self.client.post('/api/orders',headers=self.headers,json={**base,'desconto_tipo':'absurdo','desconto_valor':10})
   self.assertEqual(r.status_code,422,r.text)
   r=self.client.post('/api/orders',headers=self.headers,json={**base,'desconto_tipo':'valor','desconto_valor':200})
   self.assertEqual(r.status_code,422,r.text)
   r=self.client.post('/api/orders',headers=self.headers,json={**base,'desconto_tipo':'valor','desconto_valor':-1})
   self.assertEqual(r.status_code,422,r.text)
   r=self.client.post('/api/orders',headers=self.headers,json={**base,'desconto_tipo':'percentual','desconto_valor':101})
   self.assertEqual(r.status_code,422,r.text)
