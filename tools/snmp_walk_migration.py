import json,sys,copy,re
from pathlib import Path
p=Path(sys.argv[1] if len(sys.argv)>1 else 'combined.json')
d=json.loads(p.read_text()); o=copy.deepcopy(d); changed=[]
for t in o['zabbix_export']['templates']:
 for r in t.get('discovery_rules',[]):
  if r.get('type')!='SNMP_AGENT' or not r.get('snmp_oid','').startswith('discovery['): continue
  ps=r.get('item_prototypes',[])
  if not ps or any(x.get('type')!='SNMP_AGENT' or not re.fullmatch(r'[.0-9]+\.\{#SNMPINDEX\}',x.get('snmp_oid','')) for x in ps): continue
  pairs=re.findall(r'(\{#[A-Z0-9_]+\})\s*,\s*([.0-9]+)',r['snmp_oid'])
  if not pairs: continue
  delays={str(x.get('delay','')) for x in ps}
  if len(delays)!=1 or not next(iter(delays)).isdigit():continue
  key=r['key']+'.walk'
  if any(x.get('key')==key for x in t.get('items',[])):continue
  cols=list(dict.fromkeys([oid for _,oid in pairs]+[x['snmp_oid'].split('.{#SNMPINDEX}')[0] for x in ps]))
  t.setdefault('items',[]).append({'name':r['name']+' SNMP walk','type':'SNMP_AGENT','snmp_oid':'walk['+','.join(cols)+']','key':key,'delay':next(iter(delays)),'value_type':'TEXT'})
  r['type']='DEPENDENT';r.pop('snmp_oid');r.pop('delay',None);r['master_item']={'key':key}
  r['preprocessing']=[{'type':'SNMP_WALK_TO_JSON','parameters':['\n'.join(a+'\n'+b+'\n0' for a,b in pairs)]}]+r.get('preprocessing',[])
  for x in ps:
   oid=x.pop('snmp_oid');x['type']='DEPENDENT';x.pop('delay',None);x['master_item']={'key':key};x['preprocessing']=[{'type':'SNMP_WALK_VALUE','parameters':[oid,'0']}]+x.get('preprocessing',[])
  changed.append((t['name'],r['name'],len(ps)))
print(changed)
if not changed:sys.exit('No candidates; no output')
out=Path('combined.walk-candidate.json');out.write_text(json.dumps(o,indent=2)+'\n');json.loads(out.read_text());print(out)
