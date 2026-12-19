#!/usr/bin/env python3
"""Convert straightforward indexed SNMP LLD tables in combined.json to walk-backed items."""
import copy
import json
import re
import sys
import uuid
from pathlib import Path

source = Path(sys.argv[1] if len(sys.argv) > 1 else 'combined.json')
original = json.loads(source.read_text())
export = copy.deepcopy(original)
changes = []

def seconds(value):
    if not value:
        return 60
    match = re.fullmatch(r'(\d+)([smhdw]?)', str(value))
    if not match:
        return None
    return int(match[1]) * {'': 1, 's': 1, 'm': 60, 'h': 3600, 'd': 86400, 'w': 604800}[match[2]]

for template in export['zabbix_export']['templates']:
    for rule in template.get('discovery_rules', []):
        if rule.get('type') != 'SNMP_AGENT' or not rule.get('snmp_oid', '').startswith('discovery['):
            continue
        prototypes = rule.get('item_prototypes', [])
        if not prototypes or any(p.get('type') != 'SNMP_AGENT' or not re.fullmatch(r'[.0-9]+\.\{#SNMPINDEX\}', p.get('snmp_oid', '')) for p in prototypes):
            continue
        pairs = re.findall(r'(\{#[A-Z0-9_]+\})\s*,\s*([.0-9]+)', rule['snmp_oid'])
        if not pairs or rule['snmp_oid'].count(',') != len(pairs) - 1 + len(pairs):
            # The second condition ensures all discovery arguments are recognized.
            continue
        intervals = [seconds(p.get('delay', '1m')) for p in prototypes]
        if any(i is None or i <= 0 for i in intervals):
            continue
        key = rule['key'] + '.walk'
        if any(i.get('key') == key for i in template.get('items', [])):
            continue
        columns = list(dict.fromkeys([oid for _, oid in pairs] + [p['snmp_oid'].split('.{#SNMPINDEX}')[0] for p in prototypes]))
        master = {
            'uuid': uuid.uuid5(uuid.NAMESPACE_URL, 'zabbix-walk:' + template.get('uuid', template['name']) + ':' + key).hex,
            'name': rule['name'] + ' SNMP walk', 'type': 'SNMP_AGENT',
            'snmp_oid': 'walk[' + ','.join(columns) + ']', 'key': key,
            'delay': str(min(intervals)) + 's', 'value_type': 'TEXT'
        }
        template.setdefault('items', []).append(master)
        rule['type'] = 'DEPENDENT'
        rule.pop('snmp_oid', None)
        rule.pop('delay', None)
        rule['master_item'] = {'key': key}
        parameters = [value for macro, oid in pairs for value in (macro, oid, '0')]
        rule['preprocessing'] = [{'type': 'SNMP_WALK_TO_JSON', 'parameters': parameters}] + rule.get('preprocessing', [])
        for p in prototypes:
            oid = p.pop('snmp_oid')
            p['type'] = 'DEPENDENT'
            p.pop('delay', None)
            p['master_item'] = {'key': key}
            p['preprocessing'] = [{'type': 'SNMP_WALK_VALUE', 'parameters': [oid, '0']}] + p.get('preprocessing', [])
        changes.append((template['name'], rule['name'], len(prototypes)))

if not changes:
    sys.exit('No safe conversion candidates; combined.json not changed')
out = Path('combined.walk-candidate.json')
out.write_text(json.dumps(export, ensure_ascii=False, indent=2) + '\n')
json.loads(out.read_text())
print('Converted discovery rules and item prototypes:')
for change in changes:
    print(*change, sep=' | ')
print('Wrote', out)
