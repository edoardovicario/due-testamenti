"""Fail publication if the current day's official text is missing."""
from datetime import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo
from reader import verified_cei_reading
day=datetime.now(ZoneInfo('Europe/Rome')).date().isoformat()
data=json.loads((Path(__file__).parent/'site'/'data'/(day+'.json')).read_text(encoding='utf-8'))
assert data['date']==day
readings=data['readings']
assert {'prima lettura','vangelo'} <= {r['kind'] for r in readings}
for r in readings:
    assert verified_cei_reading(r,day), (day,r['kind'],r['reference'])
print('Testi ufficiali CEI verificati:',day,len(readings),'letture')
