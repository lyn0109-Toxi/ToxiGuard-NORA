"""Build-time FDA label and PubChem structure preparation, never a runtime API.

Requires pandas/openpyxl/RDKit; HTTP uses the Python standard library. Source
workbooks and mapping caches stay outside the deployed model bundle. Use
--data-dir PATH --download-raw for a new build, or --offline with frozen caches.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import threading
import time
import unicodedata
from urllib.parse import quote

import pandas as pd
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from rdkit import Chem, RDLogger
from rdkit.Chem import Descriptors

RDLogger.DisableLog('rdApp.warning')
ROOT: Path
RAW: Path
CURATED: Path
CACHE: Path
OFFLINE = False
PROPS = 'CanonicalSMILES,IsomericSMILES,InChIKey,Title,MolecularWeight'
SOURCES = {
 'liver': ('DILIrank 2.0', 'dilirank_2.xlsx', 'https://www.fda.gov/media/113052/download?attachment='),
 'kidney': ('DIRIL 2024', 'diril.xlsx', 'https://www.fda.gov/media/178824/download?attachment='),
 'cardiac': ('DICTrank 2023', 'dictrank.xlsx', 'https://www.fda.gov/media/178811/download?attachment='),
}
lock = threading.Lock()
next_request = 0.0


def norm(value):
 return ' '.join(unicodedata.normalize('NFKC', str(value)).casefold().split())


def atomic_json(path, value):
 temporary=path.with_name(path.name+f'.{threading.get_ident()}.tmp')
 temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
 temporary.replace(path)


def get_json(url):
 global next_request
 if OFFLINE:
  raise ValueError("Offline build is missing a frozen PubChem cache entry: " + url)
 with lock:
  now=time.monotonic(); wait=max(0,next_request-now); next_request=max(now,next_request)+0.34
 if wait: time.sleep(wait)
 try:
  request=Request(url,headers={'User-Agent':'ToxiGuardNORA-public-data-research/1.0'})
  with urlopen(request,timeout=22) as response:
   result=json.load(response)
  result['_url']=url
  return result
 except HTTPError as exc:
  return {'_error':'http_'+str(exc.code),'_url':url}
 except (URLError,TimeoutError,ValueError) as exc:
  return {'_error':type(exc).__name__,'_url':url}


def prepare_raw(download):
 expected={
  'dilirank_2.xlsx':'1ca1352ff727af68e68e250eae2ed775bca8492335140ac0afd2233248694993',
  'diril.xlsx':'602edfda3da6b62bb52f8a88cd8fff5783f0635608dd0f2b0eb44299195b50dc',
  'dictrank.xlsx':'c50e55f6de01233dca24df749a1bff4fe0745d791b4d97ba05ebd7d9d193eb92',
 }
 for _,filename,url in SOURCES.values():
  path=RAW/filename
  if not path.exists():
   if not download or OFFLINE:
    raise ValueError("Missing FDA workbook; use --download-raw: " + str(path))
   request=Request(url,headers={'User-Agent':'ToxiGuardNORA-public-data-research/1.0',
                    'Accept':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
   with urlopen(request,timeout=60) as response:
    content=response.read()
   if not content.startswith(b'PK'):
    raise ValueError("FDA response is not an XLSX workbook: " + url)
   temporary=path.with_suffix('.xlsx.tmp');temporary.write_bytes(content);temporary.replace(path)
  if hashlib.sha256(path.read_bytes()).hexdigest()!=expected[filename]:
   raise ValueError("FDA source changed; review a new version instead of silently reusing labels: " + filename)


def source_rows():
 rows=[]
 hashes={filename:hashlib.sha256((RAW/filename).read_bytes()).hexdigest() for _,filename,_ in SOURCES.values()}
 liver=pd.read_excel(RAW/'dilirank_2.xlsx',sheet_name='version 2',header=1,nrows=1336).fillna('')
 kidney=pd.read_excel(RAW/'diril.xlsx',sheet_name='A. DIRIL (317)',nrows=317).fillna('')
 cardiac=pd.read_excel(RAW/'dictrank.xlsx',sheet_name='Table S1',nrows=1318).fillna('')
 for index,item in liver.iterrows():
  category=norm(item['vDILI-Concern'])
  label=0 if category=='vno-dili-concern' else 1 if category in {'vmost-dili-concern','vless-dili-concern'} else None
  rows.append({'endpoint':'liver','source_id':'FDA-DILIrank-2.0','compound_name':str(item['CompoundName']).strip(),
   'raw_record_id':str(item['LTKBID']),'source_row':index+3,'source_sheet':'version 2','source_label':item['vDILI-Concern'],
   'raw_category':category,'label':label,'label_section':item['LabelSection'],'severity':item['SeverityClass']})
 for index,item in kidney.iterrows():
  category=norm(item['My Findings  (Toxicity)'])
  label=1 if category=='nephrotoxic' else 0 if category=='non-nephrotoxic' else None
  rows.append({'endpoint':'kidney','source_id':'FDA-DIRIL-2024','compound_name':str(item['name']).strip(),
   'raw_record_id':f'DIRIL-{index+1:03d}','source_row':index+2,'source_sheet':'A. DIRIL (317)',
   'source_label':item['My Findings  (Toxicity)'],'raw_category':category,'label':label,
   'native_pubchem_cid':str(int(float(item['PubChem_CID']))) if str(item['PubChem_CID']).strip() else '',
   'native_inchikey':str(item['inchikey']).strip(),'native_smiles':str(item['smiles']).strip()})
 for index,item in cardiac.iterrows():
  category=norm(item['DICT _ Concern'])
  label=0 if category=='no' else 1 if category in {'most','less'} else None
  rows.append({'endpoint':'cardiac','source_id':'FDA-DICTrank-2023','compound_name':str(item['Active Ingredient(s)']).strip(),
   'raw_record_id':f'DICTrank-TableS1-row{index+2:04d}','source_row':index+2,'source_sheet':'Table S1',
   'source_label':str(item['DICT _ Concern']),'raw_category':category,'label':label,
   'label_section':item['Label Section '],'severity':item['DIC Severity Level'],
   'generic_proper_name':str(item['Generic/Proper Name(s)'])})
 for row in rows:
  source,filename,url=SOURCES[row['endpoint']]
  row.update(source_name=source,source_version=source,source_url=url,raw_file=filename,
             raw_file_sha256=hashes[filename])
 return rows


def name_exclusion(name):
 text=norm(name)
 if not text: return 'missing_name'
 if re.search(r'[/+;]|\band\b|\bwith\b',text): return 'multiple_active_ingredients_or_combination_name'
 if re.search(r'(?:mab|cept|poetin|plase)(?:\s|$)|insulin|interferon|vaccine|globulin|albumin|extract|conjugated|esterified|thyroid|heparin|dextran|botulinum|filgrastim|somatropin|glatiramer|pancrelipase|hyaluronic|collagen',text):
  return 'biologic_polymer_or_mixture_name'
 return ''


def structure_exclusion(prop):
 smiles=prop.get('SMILES') or prop.get('IsomericSMILES') or prop.get('ConnectivitySMILES') or prop.get('CanonicalSMILES')
 if not smiles: return 'missing_structure'
 molecule=Chem.MolFromSmiles(smiles)
 if molecule is None: return 'invalid_smiles'
 if Descriptors.MolWt(molecule)>1200 or molecule.GetNumHeavyAtoms()>150: return 'outside_small_molecule_scope'
 fragments=Chem.GetMolFrags(molecule,asMols=True,sanitizeFrags=True)
 organic={Chem.MolToSmiles(fragment,canonical=True,isomericSmiles=True) for fragment in fragments if any(atom.GetSymbol()=='C' for atom in fragment.GetAtoms())}
 if len(organic)>1: return 'multiple_distinct_organic_fragments_no_parent_guess'
 if not organic: return 'no_organic_parent'
 return ''


def exact_name_map(name):
 path=CACHE/(hashlib.sha256(norm(name).encode()).hexdigest()+'.json')
 if path.exists():
  try:return json.loads(path.read_text())
  except json.JSONDecodeError:path.rename(path.with_suffix('.invalid-json'))
 url=f'https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{quote(name,safe="")}/property/{PROPS}/JSON?name_type=complete'
 data=get_json(url); props=data.get('PropertyTable',{}).get('Properties',[])
 result={'query':name,'query_normalized':norm(name),'query_url':url,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),'response':data}
 if data.get('_error'): result['status']='provider_'+data['_error']
 elif len(props)!=1: result.update(status='ambiguous_cids' if props else 'unresolved',candidate_cids=[p.get('CID') for p in props])
 else:
  prop=props[0]; exact=norm(prop.get('Title',''))==norm(name)
  if not exact:
   synonyms=get_json(f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{prop['CID']}/synonyms/JSON")
   result['synonym_response']=synonyms
   exact=any(norm(synonym)==norm(name) for item in synonyms.get('InformationList',{}).get('Information',[]) for synonym in item.get('Synonym',[]))
  if not exact: result['status']='no_exact_name_or_synonym_match'
  else: result.update(status='matched',property=prop,identity_match='PubChem complete-name unique CID with exact title/synonym')
 atomic_json(path,result)
 return result


def native_mappings(rows):
 native=[row for row in rows if row['endpoint']=='kidney']
 cids=sorted({row['native_pubchem_cid'] for row in native if row['native_pubchem_cid']},key=int)
 properties={}
 for start in range(0,len(cids),80):
  path=RAW/f'pubchem_native_diril_batch_{start//80}.json'
  data=json.loads(path.read_text()) if path.exists() else get_json(f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{','.join(cids[start:start+80])}/property/{PROPS}/JSON")
  if not path.exists(): atomic_json(path,data)
  properties.update({str(prop['CID']):prop for prop in data.get('PropertyTable',{}).get('Properties',[])})
 mappings={}
 for row in native:
  prop=properties.get(row['native_pubchem_cid'])
  if prop and prop.get('InChIKey')==row['native_inchikey']:
   mappings[norm(row['compound_name'])]={'status':'matched','query':row['compound_name'],'property':prop,
      'identity_match':'exact-name join to FDA DIRIL provided CID; full InChIKey verified against PubChem',
      'identity_source_record':row['raw_record_id']}
 return mappings


def export(rows,mappings,phase):
 included=[];audit=[]
 for raw in rows:
  row=dict(raw);reason='ambiguous_or_unrecognized_source_label' if row['label'] is None else name_exclusion(row['compound_name'])
  mapped=mappings.get(norm(row['compound_name']))
  if not reason and (not mapped or mapped.get('status')!='matched'): reason=(mapped or {}).get('status','mapping_pending')
  if not reason:
   prop=mapped['property'];reason=structure_exclusion(prop)
   if row['endpoint']=='kidney' and (str(prop['CID'])!=row['native_pubchem_cid'] or prop.get('InChIKey')!=row['native_inchikey']):
    reason='FDA_native_identity_conflict_requires_review'
   row.update(pubchem_cid=int(prop['CID']),canonical_smiles=prop.get('SMILES') or prop.get('IsomericSMILES') or prop.get('ConnectivitySMILES') or prop.get('CanonicalSMILES'),
      pubchem_title=prop.get('Title',''),pubchem_inchikey=prop.get('InChIKey',''),
      identity_match=mapped.get('identity_match',''),identity_source_record=mapped.get('identity_source_record',''),
      identity_query_url=mapped.get('query_url',''),structure_source='PubChem PUG REST',structure_mapping_status='exact_resolved')
  row['exclusion_reason']=reason
  if not reason: included.append(row)
  audit.append(row)
 for filename,records in [('fda_structure_training.csv',included),('fda_structure_mapping_audit.csv',audit)]:
  path=CURATED/filename;temp=path.with_suffix('.csv.tmp');pd.DataFrame(records).to_csv(temp,index=False);temp.replace(path)
 if phase=='initial':
  pd.DataFrame(included).to_csv(CURATED/'fda_structure_training_initial.csv',index=False)
 manifest={'phase':phase,'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),'source_rows':dict(Counter(r['endpoint'] for r in rows)),
  'included_rows':dict(Counter(r['endpoint'] for r in included)),
  'included_label_counts':{endpoint:dict(Counter(str(r['label']) for r in included if r['endpoint']==endpoint)) for endpoint in SOURCES},
  'excluded_reasons':dict(Counter(r['exclusion_reason'] for r in audit if r['exclusion_reason'])),
  'raw_category_counts':{endpoint:dict(Counter(r['raw_category'] for r in rows if r['endpoint']==endpoint)) for endpoint in SOURCES},
  'label_policy':'DILIrank vMost+vLess=1 vs vNo=0; DICTrank most+less=1 vs no=0; DIRIL final My Findings (Toxicity): Nephrotoxic=1 vs Non-Nephrotoxic=0; ambiguous excluded.',
  'clinical_interpretation':'Predicts curated clinical labeling concern. No-concern is not proven absence of toxicity. No clinical incidence, dose response, NOAEL or authorization inference.',
  'mapping_policy':'Unique complete-name CID AND exact title/synonym; native FDA DIRIL CID requires full InChIKey equality. No salt-name stripping, no candidate-first guessing. Multiple distinct organic fragments excluded.',
  'dictrank_source_discrepancy':'Workbook normalized labels: most341 less527 no343 ambiguous107. FDA landing page describes most341 less528 no343 ambiguous106. Workbook labels preserved unchanged.',
  'source_reuse_policy_url':'https://www.fda.gov/about-fda/about-website/website-policies',
  'reuse_note':'FDA website content is public domain unless otherwise noted. Only FDA labels and chemical identity facts used; DrugBank description/product prose not copied into curated training fields.',
  'preparation_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  'raw_files':{endpoint:{'name':filename,'source_name':source,'url':url,'sha256':hashlib.sha256((RAW/filename).read_bytes()).hexdigest()} for endpoint,(source,filename,url) in SOURCES.items()},
  'curated_sha256':hashlib.sha256((CURATED/'fda_structure_training.csv').read_bytes()).hexdigest()}
 atomic_json(ROOT/'data_manifest.json',manifest)
 print(json.dumps({'phase':phase,'included':manifest['included_rows'],'label_counts':manifest['included_label_counts'],'mapped_names':len(mappings)},ensure_ascii=False),flush=True)


def main():
 global ROOT,RAW,CURATED,CACHE,OFFLINE
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--data-dir',type=Path,required=True,help='Directory containing raw/, raw/pubchem_mapping_cache/ and curated/')
 parser.add_argument('--download-raw',action='store_true',help='Download missing pinned FDA workbooks at build time')
 parser.add_argument('--offline',action='store_true',help='Require all public structure mapping responses to be cached')
 parser.add_argument('--initial-only',action='store_true')
 args=parser.parse_args()
 ROOT=args.data_dir.resolve();RAW=ROOT/'raw';CURATED=ROOT/'curated';CACHE=RAW/'pubchem_mapping_cache';OFFLINE=args.offline
 RAW.mkdir(parents=True,exist_ok=True);CURATED.mkdir(exist_ok=True);CACHE.mkdir(exist_ok=True)
 prepare_raw(args.download_raw)
 rows=source_rows();mappings=native_mappings(rows)
 export(rows,mappings,'initial')
 if args.initial_only:return
 names_by_key={}
 for row in rows:
  key=norm(row['compound_name'])
  if row['label'] is not None and not name_exclusion(row['compound_name']) and key not in mappings:
   names_by_key.setdefault(key,row['compound_name'])
 names=[names_by_key[key] for key in sorted(names_by_key)]
 print(json.dumps({'new_name_queries':len(names)}),flush=True)
 with ThreadPoolExecutor(max_workers=8) as pool:
  futures={pool.submit(exact_name_map,name):name for name in names}
  for done,future in enumerate(as_completed(futures),1):
   name=futures[future];mappings[norm(name)]=future.result()
   if done%50==0:export(rows,mappings,f'mapping_{done}_of_{len(names)}')
 export(rows,mappings,'complete')


if __name__=='__main__':main()
