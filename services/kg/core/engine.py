"""Evidence retrieval with explicit uncertainty, source provenance and product identity."""
import json,math
from runtime import ROOT,ensure_graph,open_db
from common import normalize
class Graph:
 def __init__(self):
  self.db=open_db();self.con=ensure_graph().Connection(self.db)
  self.manifest=json.loads((ROOT/'data/manifest.json').read_text(encoding='utf-8'))
  self.allergens=json.loads((ROOT/'data/allergens.json').read_text(encoding='utf-8'))
  self.allergy_aliases={normalize(v):a['id'] for a in self.allergens for v in [a['id'],a['name'],*a['aliases']]}
 def close(self):self.con.close();self.db.close()
 trace=None
 def query(self,cypher,params=None):
  r=self.con.execute(cypher,params or {});keys=r.get_column_names();out=[]
  while r.has_next():out.append(dict(zip(keys,r.get_next())))
  if self.trace is not None:self.trace.append({'cypher':' '.join(cypher.split()),'params':params or {},'rows':len(out)})
  return out
 def resolve(self,name,kind='food'):
  if kind not in ['food','drug']:raise ValueError('Invalid entity kind.')
  if not isinstance(name,str) or not name.strip() or len(name)>200:raise ValueError('Supply a name of 1 to 200 characters.')
  table,rel=('Food','FOOD_ALIAS') if kind=='food' else ('Drug','DRUG_ALIAS')
  direct=self.query(f'MATCH (n:{table} {{id:$id}}) RETURN n.id AS id,n.name AS name',{'id':name})
  if direct:return {'status':'RESOLVED','input':name,'entity':direct[0],'mapping_scope':'explicit graph identifier'}
  rows=self.query(f'MATCH (a:Alias)-[r:{rel}]->(n:{table}) WHERE a.key=$key RETURN n.id AS id,n.name AS name,r.priority AS priority'+(',r.mapping_scope AS mapping_scope' if kind=='food' else ''),{'key':normalize(name)})
  if not rows:return {'status':'UNKNOWN_ENTITY','input':name,'candidates':[]}
  rank=min(r['priority'] for r in rows);best={r['id']:r for r in rows if r['priority']==rank}
  if len(best)!=1:return {'status':'AMBIGUOUS_ENTITY','input':name,'candidates':list(best.values())}
  x=next(iter(best.values()));return {'status':'RESOLVED','input':name,'entity':{'id':x['id'],'name':x['name']},'mapping_scope':x.get('mapping_scope','ingredient name only; product identity remains separate')}
 def pair(self,food,drug,route='unknown',limit=8):
  if route not in ['oral','unknown','ophthalmic','otic','topical','injection']:raise ValueError('Unsupported route value.')
  f=self.resolve(food);d=self.resolve(drug,'drug')
  result={'food':f,'drug':d,'records':[],'quarantined_records':[],'safety_conclusion':None,'amount_and_preparation_match':'NOT_VERIFIED','route':route}
  if f['status']!='RESOLVED' or d['status']!='RESOLVED':return {**result,'status':'UNKNOWN_ENTITY_MAPPING'}
  if route not in ['oral','unknown']:return {**result,'status':'ROUTE_NOT_SUPPORTED_FOR_DIETARY_CHECK'}
  sourceids={f['entity']['id']}
  for x in self.query('MATCH (src:Food)-[:MAPPED_TO]->(f:Food) WHERE f.id=$id RETURN src.id AS id',{'id':f['entity']['id']}):sourceids.add(x['id'])
  for x in self.query('MATCH (a:Alias)-[:FOOD_ALIAS]->(n:Food) WHERE a.key=$key AND starts_with(n.kind,$prefix) RETURN n.id AS id',{'key':normalize(food),'prefix':'DDID:'}):sourceids.add(x['id'])
  result['evidence_food_ids']=sorted(sourceids)
  result['retrieval_scope']='Resolved food plus exact-name source mappings; study preparation is not assumed equivalent.'
  rows=self.query('MATCH (f:Food)-[:FOOD_STUDY]->(s:Study)-[:STUDY_DRUG]->(d:Drug) WHERE f.id IN $foods AND d.id=$drug AND s.human=true RETURN s.id AS id,s.quarantined AS quarantined,s.properties AS properties ORDER BY s.id',{'foods':sorted(sourceids),'drug':d['entity']['id']})
  records=[];bad=[]
  for x in rows:
   s=json.loads(x['properties']);r=s['record'];pmid=r.get('PMID','');doi=r.get('DOI','')
   item={'id':x['id'],'source':'DDID','source_effect':r['Effect'],'pmid':pmid if pmid.isdigit() else None,'publication_url':'https://pubmed.ncbi.nlm.nih.gov/'+pmid+'/' if pmid.isdigit() else ('https://doi.org/'+doi if doi not in ['','NA'] else None),'title':r['Reference'],'reported_result':r['Result'],'food_dose':r['Dose'],'food_note':r['Note'],'drug_dose':r['Drug_Dose'],'dosage_form':r['Dosage_Form'],'study_timing':r['Time'],'design':r['Experimental_Design'],'participants':r['Experimental_Individuals_Number'],'flags':s['flags']}
   (bad if x['quarantined'] else records).append(item)
  return {**result,'status':'HUMAN_STUDY_EVIDENCE_FOUND' if records else ('QUALITY_REVIEW_REQUIRED' if bad else 'UNKNOWN_NO_MATCHING_HUMAN_EVIDENCE'),'matched_records':len(records),'records':records[:limit],'quarantined_records':bad[:limit],'interpretation':'Source effect categories are not personal benefit/harm judgements. Study timings are experimental context, not schedule instructions.'}
 def timing(self,med):
  if not isinstance(med,dict) or not isinstance(med.get('name'),str):raise ValueError('Medication needs a name.')
  d=self.resolve(med['name'],'drug');route=med.get('route','unknown');sid=med.get('set_id')
  if not isinstance(route,str) or route not in ['oral','unknown','ophthalmic','otic','topical','injection']:raise ValueError('Invalid medication route.')
  if sid is not None and (not isinstance(sid,str) or len(sid)>100):raise ValueError('Invalid medication product ID.')
  out={'medication':med['name'],'drug':d,'rules':[],'product_options':[],'schedule_generated':False,'clinical_approval':False}
  if d['status']!='RESOLVED':return {**out,'status':'UNKNOWN_MEDICATION'}
  if route not in ['oral','unknown']:return {**out,'status':'ROUTE_NOT_SUPPORTED_FOR_MEAL_TIMING'}
  products=self.query('MATCH (d:Drug)-[:HAS_PRODUCT]->(p:Product) WHERE d.id=$id RETURN p.id AS id,p.title AS title,p.set_id AS set_id,p.formulation AS formulation,p.effective_time AS effective_time',{'id':d['entity']['id']})
  out['product_options']=products
  if not products:return {**out,'status':'NO_PRODUCT_LABEL_COVERAGE'}
  if not sid:return {**out,'status':'PRODUCT_CONFIRMATION_REQUIRED','message':'Select the exact product label before applying meal instructions. A generic name does not establish formulation.'}
  selected=[p for p in products if p['set_id']==sid]
  if not selected:return {**out,'status':'PRODUCT_ID_NOT_MAPPED_TO_THIS_MEDICATION'}
  p=selected[0];out['selected_product']=p;out['route_confirmation']=route=='oral'
  rows=self.query('MATCH (p:Product)-[:HAS_RULE]->(r:TimingRule)-[:SUPPORTED_BY]->(s:Statement) WHERE p.id=$id RETURN r.properties AS rule,s.text AS evidence_text,s.section AS section,s.details AS source',{'id':p['id']})
  for row in rows:
   rule=json.loads(row['rule']);src=json.loads(row['source']);out['rules'].append({'kind':rule['kind'],'parameters':rule['parameters'],'review_status':rule['review_status'],'production_approved':False,'source_url':src['source_url'],'source_effective_time':src['effective_time'],'section':row['section'],'evidence_text':row['evidence_text']})
  candidates=self.query('MATCH (p:Product)-[:HAS_STATEMENT]->(s:Statement) WHERE p.id=$id RETURN s.category AS category,s.section AS section,s.text AS text,s.details AS source LIMIT 5',{'id':p['id']})
  out['label_context']=[{**x,'source':json.loads(x['source'])} for x in candidates]
  return {**out,'status':'LABEL_EVIDENCE_REQUIRES_CLINICAL_REVIEW' if rows else 'NO_NORMALIZED_TIMING_RULE_FOUND','message':'Product-specific source retrieval only. Preserve the prescribed regimen; no automatic clock times or unsupported windows are created.'}
 def profile(self):
  rows=self.query('MATCH (p:Person {id:$id})-[:TAKES]->(d:Drug) RETURN d.name AS name',{'id':'demo_user'})
  return {'id':'demo_user','synthetic':True,'allergies':['sesame'],'medications':[{'name':r['name'],'route':'oral'} for r in rows]}
 def check_meal(self,payload):
  if not isinstance(payload,dict):raise ValueError('Expected a JSON object.')
  person=payload.get('person',{});meal=payload.get('meal',{})
  if not isinstance(person,dict) or not isinstance(meal,dict):raise ValueError('person and meal must be objects.')
  allergies=person.get('allergies');meds=person.get('medications');items=meal.get('items')
  if allergies is not None and (not isinstance(allergies,list) or len(allergies)>20 or any(not isinstance(x,str) or len(x)>100 for x in allergies)):raise ValueError('allergies must contain at most 20 names.')
  if meds is not None and (not isinstance(meds,list) or len(meds)>10):raise ValueError('medications must contain at most 10 medication objects.')
  if not isinstance(items,list) or not items or len(items)>30:raise ValueError('meal.items needs 1 to 30 items.')
  if meal.get('cross_contact','unknown') not in ['unknown','reported_possible','reported_controlled']:raise ValueError('Invalid cross_contact value.')
  knownallergies={self.allergy_aliases[normalize(x)] for x in allergies or [] if normalize(x) in self.allergy_aliases}
  unsupported=[x for x in allergies or [] if normalize(x) not in self.allergy_aliases]
  flat=[]
  def visit(x,path,depth=0):
   if depth>4 or len(flat)>=100:raise ValueError('Too many nested ingredients.')
   if not isinstance(x,dict) or not isinstance(x.get('name'),str) or not x['name'].strip() or len(x['name'])>200:raise ValueError('Each item needs a food name.')
   state=x.get('status','predicted')
   if state not in ['confirmed','predicted','unknown']:raise ValueError('Item status must be confirmed, predicted or unknown.')
   if 'ingredients_complete' in x and not isinstance(x['ingredients_complete'],bool):raise ValueError('ingredients_complete must be boolean.')
   confidence=x.get('confidence')
   if confidence is not None and (isinstance(confidence,bool) or not isinstance(confidence,(int,float)) or not math.isfinite(confidence) or not 0<=confidence<=1):raise ValueError('Confidence must be a finite number from 0 to 1.')
   resolved=self.resolve(x['name']);row={'path':path,'name':x['name'],'status':state,'ingredients_complete':x.get('ingredients_complete',False),'resolution':resolved,'allergen_matches':[],'confidence':confidence}
   if state!='unknown' and resolved['status']=='RESOLVED':
    hits=self.query('MATCH (f:Food)-[r:HAS_ALLERGEN]->(a:Allergen) WHERE f.id=$id RETURN a.id AS id,a.name AS name,r.source_url AS source_url,r.review_status AS review_status',{'id':resolved['entity']['id']})
    row['allergen_matches']=[{**h,'finding':'CONFIRMED_INGREDIENT_ALLERGEN' if state=='confirmed' else 'POTENTIAL_ALLERGEN_REQUIRES_CONFIRMATION'} for h in hits if h['id'] in knownallergies]
   flat.append(row)
   nested=x.get('ingredients',[])
   if not isinstance(nested,list):raise ValueError('ingredients must be a list.')
   for j,child in enumerate(nested):visit(child,path+'.ingredients['+str(j)+']',depth+1)
  for i,x in enumerate(items):visit(x,'items['+str(i)+']')
  confirmed=[{**a,'ingredient':x['name'],'path':x['path']} for x in flat for a in x['allergen_matches'] if a['finding']=='CONFIRMED_INGREDIENT_ALLERGEN']
  potential=[{**a,'ingredient':x['name'],'path':x['path']} for x in flat for a in x['allergen_matches'] if a['finding']!='CONFIRMED_INGREDIENT_ALLERGEN']
  incomplete=[{'name':x['name'],'path':x['path'],'reason':'UNMAPPED_OR_AMBIGUOUS_FOOD' if x['resolution']['status']!='RESOLVED' else ('INGREDIENTS_UNCERTAIN' if x['status']=='unknown' or not x['ingredients_complete'] else 'MODEL_PREDICTION_NOT_CONFIRMED')} for x in flat if x['status']!='confirmed' or not x['ingredients_complete'] or x['resolution']['status']!='RESOLVED']
  allergy_status='CONFIRMED_INGREDIENT_ALLERGEN_MATCH' if confirmed else ('POTENTIAL_ALLERGEN_MATCH' if potential else 'UNABLE_TO_CLEAR_ALLERGEN_RISK')
  if allergies is None:allergy_status='PROFILE_ALLERGIES_NOT_PROVIDED'
  checks=[];timing=[];seen=set()
  for med in meds or []:
   timing.append(self.timing(med))
   for x in flat:
    if x['status']=='unknown':continue
    key=(normalize(x['name']),normalize(med['name']),med.get('route','unknown'))
    if key in seen:continue
    seen.add(key);p=self.pair(x['name'],med['name'],med.get('route','unknown'));p.update(item_status=x['status'],item_path=x['path'],requires_food_confirmation=x['status']!='confirmed');checks.append(p)
  return {'profile_synthetic':person.get('synthetic') is True,'items':flat,'allergy':{'status':allergy_status,'confirmed_matches':confirmed,'potential_matches':potential,'uncertain_components':incomplete,'unsupported_profile_allergies':unsupported,'cross_contact':meal.get('cross_contact','unknown'),'cross_contact_verification':'Not established from a photograph or this graph.','coverage':'Explicit mappings for selected source foods only. The nine major groups are not all possible allergens. No negative allergy clearance is issued.'},'food_drug':{'status':'CHECKS_COMPLETED_WITH_COVERAGE_LIMITS' if meds else ('NO_MEDICATIONS_REPORTED' if meds==[] else 'MEDICATION_PROFILE_NOT_PROVIDED'),'checks':checks,'unresolved_components':[x for x in incomplete if x['reason']=='INGREDIENTS_UNCERTAIN']},'meal_timing':timing,'overall_safety':'NOT_DETERMINED','notes':['Food recognition cannot verify hidden ingredients, oil, sauces or preparation cross-contact.','User confirmation identifies reported ingredients; it is not a laboratory verification.','Missing study evidence does not mean no interaction. Amount and preparation applicability require review.','Medication instructions are retrieved separately for exact products; no medication schedule or dose changes are generated.']}
