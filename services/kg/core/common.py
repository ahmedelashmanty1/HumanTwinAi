import unicodedata,re,json,hashlib
def normalize(value):
 if not isinstance(value,str):raise ValueError('Names must be strings.')
 value=unicodedata.normalize('NFKC',value).casefold().replace('_',' ')
 return ' '.join(re.sub(r'[\u064b-\u065f\u0670\u0640]','',value).split())
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24]
