"""Author the fictional export files. All values are scenario inputs."""
import csv
import json
from pathlib import Path

DATA = Path(__file__).parent / "exports"

# Daily charges in USD cents and independently authored input token counts (thousands).
series = [
    ("Bedrock", "Claude Sonnet", "search", "Search",
     [2340,2450,2210,2600,2830,1950,1880,2860,3200,4980,5620,5320,4310,4480],
     [320,340,310,360,390,280,270,395,410,800,890,850,720,730]),
    ("Azure OpenAI", "GPT-4o", "assist", "Support",
     [1840,1700,1650,1980,1950,1430,1200,1910,1860,1810,2010,2280,1600,1580],
     [440,400,390,510,490,320,300,450,440,450,510,580,390,380]),
    ("Vertex AI", "Gemini Pro", "etl", "Data",
     [1320,1480,1260,1480,1620,1020,1040,1460,1350,1570,1620,1460,1140,1200],
     [710,730,680,740,770,580,590,720,690,750,790,720,610,630]),
    ("OpenAI", "GPT-4o", "triage", "Support",
     [850,910,960,1010,980,800,780,1020,890,970,1080,1030,890,920],
     [210,230,240,260,240,205,200,255,220,235,270,260,215,225]),
    ("Anthropic", "Claude Sonnet", "lab", None,
     [480,560,480,640,720,400,510,580,640,720,830,970,600,590], None),
    ("Gemini", "Gemini Pro", "index", "Search",
     [360,390,410,435,420,280,220,380,420,430,510,490,410,390],
     [150,160,170,175,170,130,110,160,180,185,210,205,165,160]),
]


def generate():
    DATA.mkdir(exist_ok=True)
    with (DATA/'cloud.csv').open('w', newline='') as cloud, (DATA/'direct.jsonl').open('w') as direct, (DATA/'usage.csv').open('w', newline='') as usage:
        charges = csv.writer(cloud, lineterminator='\n')
        counts = csv.writer(usage, lineterminator='\n')
        charges.writerow(['day','channel','model','resource','usd_cents'])
        counts.writerow(['day','channel','model','resource','input_tokens'])
        for channel, model, resource, team, amounts, tokens in series:
            for day, amount in enumerate(amounts, 1):
                key = [f'2025-09-{day:02}', channel, model, resource]
                if channel in ('Bedrock','Azure OpenAI','Vertex AI'):
                    charges.writerow([*key,amount])
                else:
                    direct.write(json.dumps(dict(date=key[0], vendor=channel, model=model,
                                                 project=resource, cents=amount))+'\n')
                if tokens:
                    counts.writerow([*key,tokens[day-1]*1000])
    (DATA/'owners.json').write_text(json.dumps(
        {resource: team for _,_,resource,team,_,_ in series if team}, indent=2)+'\n')


if __name__ == '__main__':
    generate()
