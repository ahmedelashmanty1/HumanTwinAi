"""Accept food model predictions. Prediction confidence never becomes confirmation."""
import math,json,argparse
from engine import Graph
def from_predictions(predictions,person):
 if not isinstance(predictions,list) or not 1<=len(predictions)<=30:raise ValueError('Expected 1 to 30 model predictions.')
 items=[]
 for p in predictions:
  if not isinstance(p,dict):raise ValueError('Each prediction must be an object with label or name.')
  label=p.get('label',p.get('name'));score=p.get('score',p.get('confidence'))
  if not isinstance(label,str) or not label.strip() or len(label)>200:raise ValueError('Prediction label must contain 1 to 200 characters.')
  if score is not None and (isinstance(score,bool) or not isinstance(score,(int,float)) or not math.isfinite(score) or not 0<=score<=1):raise ValueError('Prediction confidence must be from 0 to 1.')
  items.append({'name':label,'status':'predicted','confidence':score,'ingredients_complete':False})
 return {'person':person,'meal':{'items':items,'cross_contact':'unknown'},'recognition_origin':'external_food_model_predictions'}
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('predictions_json');args=ap.parse_args()
 data=json.load(open(args.predictions_json,encoding='utf-8'));g=Graph()
 try:
  payload=from_predictions(data['predictions'],data['person']);print(json.dumps(g.check_meal(payload),ensure_ascii=False,indent=2))
 finally:g.close()
