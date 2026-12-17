import copy,json
from runtime import ROOT
def cases():
 products=json.loads((ROOT/'data/products.json').read_text(encoding='utf-8'))
 def med(name):
  p=next(p for p in products if p['ingredient']==name)
  return {'name':name,'route':'oral','set_id':p['set_id']}
 base={'person':{'id':'demo_user','synthetic':True,'allergies':['sesame'],'medications':[med('simvastatin')]},'meal':{'cross_contact':'unknown','items':[{'name':'rice','status':'confirmed','ingredients_complete':True},{'name':'chicken','status':'confirmed','ingredients_complete':False},{'name':'sauce','status':'unknown','ingredients_complete':False}]}}
 a=copy.deepcopy(base);a['meal']['items'][2]['ingredients']=[{'name':'tahini','status':'confirmed','ingredients_complete':True}]
 b=copy.deepcopy(base)
 c={'person':copy.deepcopy(base['person']),'meal':{'cross_contact':'unknown','items':[{'name':'grapefruit juice','status':'confirmed','ingredients_complete':True}]}}
 d={'person':{'id':'demo_user','synthetic':True,'allergies':['sesame'],'medications':[med('ciprofloxacin')]},'meal':{'cross_contact':'unknown','items':[{'name':'milk','status':'confirmed','ingredients_complete':True}]}}
 return {'confirmed_tahini':a,'unknown_sauce':b,'grapefruit_statin':c,'milk_ciprofloxacin':d}
