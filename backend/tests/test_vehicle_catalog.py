import unittest,sys,io,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from main import _catalog_cached
class FakeResponse:
 def __init__(self,data):self.data=data
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def read(self,n):return json.dumps(self.data).encode()
class CatalogTests(unittest.TestCase):
 def test_primary_sorted(self):
  def mocked(req,timeout):return FakeResponse([{'code':'2','name':'Chevrolet'},{'code':'1','name':'Audi'}])
  with patch('urllib.request.urlopen',side_effect=mocked):
   self.assertEqual([r['name'] for r in _catalog_cached('cars/brands',9999991)],['Audi','Chevrolet'])
 def test_fallback_when_primary_fails(self):
  def mocked(req,timeout):
   if 'parallelum' in req.full_url:raise OSError('offline')
   return FakeResponse([{'valor':'23','nome':'VW - VolksWagen'}])
  with patch('urllib.request.urlopen',side_effect=mocked):
   self.assertEqual(_catalog_cached('cars/brands',9999992),[{'code':'23','name':'VW - VolksWagen'}])
 def test_models_fallback(self):
  def mocked(req,timeout):
   if 'parallelum' in req.full_url:raise OSError('offline')
   return FakeResponse([{'valor':'123','modelo':'CRUZE LT 1.8'}])
  with patch('urllib.request.urlopen',side_effect=mocked):
   self.assertEqual(_catalog_cached('cars/brands/23/models',9999993),[{'code':'123','name':'CRUZE LT 1.8'}])
